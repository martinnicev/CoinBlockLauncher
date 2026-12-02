"""BYOF ingestion: verify a user-supplied dump and link it to a game card.

Pipeline (runs in a background thread):
  1. extension check (a .zip is opened and the single matching ROM inside is
     extracted - handy for cartridge dumps kept zipped)
  2. chunked SHA-256 with live progress events
  3. compare against expected_sha256 (unless bypass is on, or no reference
     hash is configured)
  4. place the file in user_files/<game_id>/ (copy, hardlink or in-place
     reference depending on size / settings)
  5. record it in state.json and unlock the card

CoinBlock Launcher never downloads or ships game data. Everything here operates on a
file the user points at.
"""
from __future__ import annotations

import os
import shutil
import threading
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Optional

from . import hashing, paths
from .manifest import normalise_hashes

Emit = Callable[[dict[str, Any]], None]

# Formats that are folders on disk; the user points at a file inside and the
# folder must stay where it is, so these are always linked by reference.
REFERENCE_ONLY_EXTS = {".rpx"}
KEY_FILE_NAMES = {"prod.keys"}
MAX_ZIP_MEMBER = 512 * 1024 * 1024  # don't auto-extract huge members from zips


class IngestError(Exception):
    pass


@dataclass
class IngestResult:
    ok: bool
    game_id: str
    path: str = ""
    original: str = ""
    sha256: str = ""
    hash_status: str = ""          # match | mismatch_bypassed | no_reference
    link_mode: str = ""
    message: str = ""
    needs_keys: bool = False
    extra: dict[str, Any] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        return self.__dict__.copy()


def ext_of(path: Path) -> str:
    name = path.name.lower()
    # multi-part extensions we care about
    for multi in (".nkit.iso", ".nkit.gcz"):
        if name.endswith(multi):
            return ".iso" if multi.endswith(".iso") else ".gcz"
    return path.suffix.lower()


def check_extension(game: dict[str, Any], path: Path) -> str:
    ext = ext_of(path)
    accepted = [e.lower() for e in game.get("accepted_extensions", [])]
    if ext not in accepted and ext != ".zip":
        raise IngestError(
            f"'{path.name}' has extension '{ext or '(none)'}' - "
            f"{game['title']} accepts: {', '.join(accepted)}"
        )
    return ext


def extract_from_zip(game: dict[str, Any], zpath: Path, dest_dir: Path) -> Path:
    accepted = {e.lower() for e in game.get("accepted_extensions", [])}
    try:
        zf = zipfile.ZipFile(zpath)
    except zipfile.BadZipFile as exc:
        raise IngestError(f"'{zpath.name}' is not a valid zip archive") from exc
    with zf:
        members = [
            m for m in zf.infolist()
            if not m.is_dir() and Path(m.filename).suffix.lower() in accepted
        ]
        if not members:
            raise IngestError(
                f"No {', '.join(sorted(accepted))} file found inside '{zpath.name}'"
            )
        if len(members) > 1:
            names = ", ".join(Path(m.filename).name for m in members[:5])
            raise IngestError(f"'{zpath.name}' holds several candidate files ({names}); unzip it and pick one")
        m = members[0]
        if m.file_size > MAX_ZIP_MEMBER:
            raise IngestError("File inside the zip is too large to auto-extract; unzip it first")
        safe_name = Path(m.filename).name  # strip any directory parts (zip-slip safe)
        dest_dir.mkdir(parents=True, exist_ok=True)
        target = dest_dir / safe_name
        with zf.open(m) as src, target.open("wb") as dst:
            shutil.copyfileobj(src, dst, 1024 * 1024)
        return target


def decide_link_mode(settings: dict[str, Any], src: Path, dest_dir: Path) -> str:
    mode = settings.get("link_mode", "auto")
    if ext_of(src) in REFERENCE_ONLY_EXTS:
        return "reference"
    if mode in ("copy", "hardlink", "reference"):
        return mode
    limit = int(settings.get("copy_size_limit_mb", 1024)) * 1024 * 1024
    if src.stat().st_size <= limit:
        return "copy"
    # big file: hardlink if on the same volume, else reference in place
    try:
        dest_dir.mkdir(parents=True, exist_ok=True)
        if os.stat(src).st_dev == os.stat(dest_dir).st_dev:
            return "hardlink"
    except OSError:
        pass
    return "reference"


def place_file(src: Path, dest_dir: Path, mode: str) -> tuple[Path, str]:
    dest_dir.mkdir(parents=True, exist_ok=True)
    if mode == "reference":
        return src.resolve(), "reference"
    target = dest_dir / src.name
    if target.resolve() == src.resolve():
        return target, mode
    if target.exists():
        target.unlink()
    if mode == "hardlink":
        try:
            os.link(src, target)
            return target, "hardlink"
        except OSError:
            # different volume / FS without hardlinks -> fall back to reference
            return src.resolve(), "reference"
    shutil.copy2(src, target)
    return target, "copy"


def verify_hash(game: dict[str, Any], digest: str, bypass: bool) -> str:
    expected = normalise_hashes(game.get("expected_sha256"))
    if not expected:
        return "no_reference"
    if digest.lower() in expected:
        return "match"
    if bypass:
        return "mismatch_bypassed"
    raise IngestError(
        "SHA-256 does not match the known-good dump(s) for "
        f"{game['title']}.\n  got:      {digest}\n  expected: {', '.join(expected)}\n"
        "Turn on 'Bypass hash check' (per game or in Settings) to accept patched/alternate dumps."
    )


def ingest_game_file(
    game: dict[str, Any],
    file_path: str | Path,
    state: Any,
    emit: Optional[Emit] = None,
    cancel: Optional[threading.Event] = None,
) -> IngestResult:
    """Blocking ingest. Call from a worker thread (see IngestManager)."""
    emit = emit or (lambda e: None)
    gid = game["id"]
    src = Path(file_path)
    if not src.is_file():
        raise IngestError(f"File not found: {src}")

    ext = check_extension(game, src)
    dest_dir = paths.game_dir(gid)
    extracted: Optional[Path] = None
    if ext == ".zip" and ".zip" not in [e.lower() for e in game["accepted_extensions"]]:
        emit({"type": "ingest_status", "game_id": gid, "message": f"Extracting {src.name}..."})
        extracted = extract_from_zip(game, src, dest_dir)
        work = extracted
    else:
        work = src

    emit({"type": "ingest_status", "game_id": gid, "message": f"Hashing {work.name}..."})

    def on_progress(done: int, total: int) -> None:
        emit({"type": "ingest_progress", "game_id": gid, "done": done, "total": total,
              "percent": round(100.0 * done / total, 1) if total else 100.0})

    try:
        digest = hashing.sha256_file(work, progress=on_progress, cancel=cancel)
        per_game_bypass = bool(state.game(gid).get("bypass_hash_check"))
        bypass = per_game_bypass or bool(state.settings.get("bypass_hash_check"))
        hash_status = verify_hash(game, digest, bypass)
    except Exception:
        if extracted and extracted.exists():
            extracted.unlink()
        raise

    if extracted is not None:
        final, mode = extracted, "extracted"
    else:
        mode = decide_link_mode(state.settings, work, dest_dir)
        emit({"type": "ingest_status", "game_id": gid, "message": f"Linking file ({mode})..."})
        final, mode = place_file(work, dest_dir, mode)

    # remove an older linked copy that we own, if it's a different file
    previous = state.game(gid).get("file")
    if previous and previous.get("link_mode") in ("copy", "hardlink", "extracted"):
        old = Path(previous.get("path", ""))
        try:
            if old.exists() and old.resolve() != final.resolve() and dest_dir in old.resolve().parents:
                old.unlink()
        except OSError:
            pass

    record = {
        "path": str(final),
        "original": str(src.resolve()),
        "sha256": digest,
        "hash_status": hash_status,
        "link_mode": mode,
        "size": final.stat().st_size,
    }
    state.update_game(gid, file=record)
    needs_keys = bool(game.get("requires_prod_keys")) and not keys_linked(state, gid)

    msg = {
        "match": "Verified - matches a known-good dump.",
        "no_reference": "Linked. No reference hash in the manifest, so the dump was recorded but not verified.",
        "mismatch_bypassed": "Linked with hash check bypassed (alternate/patched dump).",
    }[hash_status]
    return IngestResult(True, gid, str(final), str(src), digest, hash_status, mode, msg, needs_keys)


def keys_linked(state: Any, game_id: str) -> bool:
    k = state.game(game_id).get("keys")
    return bool(k and Path(k.get("path", "")).is_file())


def ingest_keys(game: dict[str, Any], file_path: str | Path, state: Any) -> dict[str, Any]:
    """Copy the user's OWN prod.keys (dumped from their console) into user_files/<id>/keys/."""
    src = Path(file_path)
    if not src.is_file():
        raise IngestError(f"File not found: {src}")
    if src.suffix.lower() != ".keys":
        raise IngestError("Expected a .keys file (prod.keys dumped from your own console)")
    size = src.stat().st_size
    if size == 0 or size > 1024 * 1024:
        raise IngestError("That doesn't look like a prod.keys file (unexpected size)")
    text = src.read_text(encoding="utf-8", errors="replace")
    lines = [ln for ln in text.splitlines() if "=" in ln]
    if len(lines) < 5:
        raise IngestError("That doesn't look like a prod.keys file (expected 'name = hex' lines)")
    dest = paths.game_dir(game["id"]) / "keys" / "prod.keys"
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dest)
    rec = {"path": str(dest), "sha256": hashing.sha256_file(dest)}
    state.update_game(game["id"], keys=rec)
    return rec


class IngestManager:
    """Runs ingest jobs on background threads and reports via emit()."""

    def __init__(self, state: Any, emit: Emit):
        self.state = state
        self.emit = emit
        self._jobs: dict[str, threading.Event] = {}
        self._lock = threading.Lock()

    def busy(self, game_id: str) -> bool:
        with self._lock:
            return game_id in self._jobs

    def cancel(self, game_id: str) -> bool:
        with self._lock:
            ev = self._jobs.get(game_id)
        if ev:
            ev.set()
            return True
        return False

    def start(self, game: dict[str, Any], file_path: str,
              on_done: Optional[Callable[[IngestResult], None]] = None) -> bool:
        gid = game["id"]
        with self._lock:
            if gid in self._jobs:
                return False
            cancel = threading.Event()
            self._jobs[gid] = cancel

        def run() -> None:
            try:
                result = ingest_game_file(game, file_path, self.state, self.emit, cancel)
                self.emit({"type": "ingest_done", **result.as_dict()})
                if on_done:
                    on_done(result)
            except hashing.HashCancelled:
                self.emit({"type": "ingest_error", "game_id": gid, "message": "Cancelled."})
            except IngestError as exc:
                self.emit({"type": "ingest_error", "game_id": gid, "message": str(exc)})
            except Exception as exc:  # never let a worker die silently
                self.emit({"type": "ingest_error", "game_id": gid, "message": f"Unexpected error: {exc!r}"})
            finally:
                with self._lock:
                    self._jobs.pop(gid, None)

        threading.Thread(target=run, name=f"ingest-{gid}", daemon=True).start()
        return True
