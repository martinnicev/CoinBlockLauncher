"""Automatic box art.

CoinBlock Launcher ships no artwork. When "Download covers" is on, it fetches box art at
runtime from the libretro-thumbnails project (the same thumbnails RetroArch
shows), using the No-Intro / Redump names in each game's ``cover_art`` entry,
and caches it in user_files/_coinblock/covers/. A cover.png the player puts in
user_files/<id>/ always wins over a downloaded one.

Only https://raw.githubusercontent.com/libretro-thumbnails/... is contacted,
only PNG data is accepted, and a miss is remembered for a week so a game with no
thumbnail doesn't cause a request on every start.
"""
from __future__ import annotations

import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Callable, Iterable, Optional

from . import paths

HOST = "raw.githubusercontent.com"
BASE = f"https://{HOST}/libretro-thumbnails/"
# libretro-thumbnails has no Switch set, so Switch games use the cover file from their
# English Wikipedia article (fetched at runtime, like the libretro ones; nothing is shipped)
WIKI_HOST = "upload.wikimedia.org"
WIKI_BASE = f"https://{WIKI_HOST}/wikipedia/en/"
JPEG_MAGIC = b"\xff\xd8\xff"
UA = "CoinBlockLauncher-covers (+https://github.com/martinnicev/CoinBlockLauncher)"
MAX_BYTES = 6 * 1024 * 1024
MISS_TTL = 7 * 24 * 3600
PNG_MAGIC = b"\x89PNG\r\n\x1a\n"
TARGET_WIDTH = 600  # cards are ~240 px wide, the detail page ~450 px; 2x for HiDPI


class CoverError(Exception):
    pass


def covers_dir() -> Path:
    return paths.internal_dir() / "covers"


def _safe(game_id: str) -> str:
    safe = "".join(c for c in game_id if c.isalnum() or c in "-_")
    if not safe:
        raise ValueError("invalid game id")
    return safe


def cached_path(game_id: str) -> Optional[Path]:
    """The downloaded cover for a game, if there is one."""
    d = covers_dir()
    for ext in (".jpg", ".png"):
        p = d / (_safe(game_id) + ext)
        if p.is_file() and p.stat().st_size > 0:
            return p
    return None


def _miss_path(game_id: str) -> Path:
    return covers_dir() / (_safe(game_id) + ".miss")


def recently_missed(game_id: str, now: Optional[float] = None) -> bool:
    p = _miss_path(game_id)
    try:
        return (now or time.time()) - p.stat().st_mtime < MISS_TTL
    except OSError:
        return False


def candidate_urls(art: Optional[dict[str, Any]]) -> list[str]:
    """Thumbnail URLs to try, in order. libretro-thumbnails replaces &*/:`<>?\\| with _."""
    if not isinstance(art, dict) or not art.get("system"):
        return []
    if art["system"] == "wikipedia":
        import hashlib
        out = []
        for name in art.get("names") or []:
            f = str(name).replace(" ", "_")
            h = hashlib.md5(f.encode("utf-8")).hexdigest()
            out.append(f"{WIKI_BASE}{h[0]}/{h[:2]}/{urllib.parse.quote(f)}")
        return out
    system = urllib.parse.quote(str(art["system"]))
    out = []
    for name in art.get("names") or []:
        clean = "".join("_" if c in '&*/:`<>?\\|"' else c for c in str(name))
        out.append(f"{BASE}{system}/master/Named_Boxarts/{urllib.parse.quote(clean)}.png")
    return out


def _check_url(url: str) -> None:
    u = urllib.parse.urlparse(url)
    host = (u.hostname or "").lower()
    ok = u.scheme == "https" and (
        (host == HOST and u.path.startswith("/libretro-thumbnails/"))
        or (host == WIKI_HOST and u.path.startswith("/wikipedia/en/")))
    if not ok:
        raise CoverError(f"Refusing to fetch a cover from {url}")


def _get(url: str, timeout: float = 20) -> bytes:
    _check_url(url)
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "image/png, image/jpeg"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        _check_url(resp.geturl())
        data = resp.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise CoverError("cover too large")
    if not (data.startswith(PNG_MAGIC) or data.startswith(JPEG_MAGIC)):
        raise CoverError("not a PNG or JPEG")
    return data


def _shrink(png: bytes, dest_stem: Path) -> Path:
    """Scale big box art down to TARGET_WIDTH and store it as JPEG when pygame can;
    otherwise keep the PNG as it is. Returns the written file."""
    try:
        import io
        import os

        os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
        import pygame  # already a CoinBlock Launcher dependency (Controllers window)

        img = pygame.image.load(io.BytesIO(png), "cover.jpg" if png.startswith(JPEG_MAGIC) else "cover.png")
        w, h = img.get_size()
        flat = pygame.Surface((w, h), 0, 24)  # JPEG has no alpha: flatten onto the app's background
        flat.fill((11, 15, 30))
        flat.blit(img, (0, 0))
        img = flat
        if w > TARGET_WIDTH:
            img = pygame.transform.smoothscale(img, (TARGET_WIDTH, max(1, round(h * TARGET_WIDTH / w))))
        out = dest_stem.with_suffix(".jpg")
        tmp = out.with_name(out.stem + ".part.jpg")
        pygame.image.save(img, str(tmp))
        if tmp.stat().st_size == 0:
            raise OSError("empty jpeg")
        os.replace(tmp, out)
        return out
    except Exception:
        out = dest_stem.with_suffix(".jpg" if png.startswith(JPEG_MAGIC) else ".png")
        tmp = out.with_suffix(".part")
        tmp.write_bytes(png)
        tmp.replace(out)
        return out


def fetch_one(game: dict[str, Any], fetch: Callable[[str], bytes] = _get) -> Optional[Path]:
    """Download one game's cover into the cache. Returns its path, or None when no
    thumbnail exists for it (remembered for a week). Network errors raise."""
    gid = game["id"]
    urls = candidate_urls(game.get("cover_art"))
    if not urls:
        return None
    covers_dir().mkdir(parents=True, exist_ok=True)
    last_error: Optional[Exception] = None
    for url in urls:
        try:
            data = fetch(url)
        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                continue
            last_error = exc
            continue
        except CoverError:
            continue
        for old in covers_dir().glob(_safe(gid) + ".*"):
            try:
                old.unlink()
            except OSError:
                pass
        return _shrink(data, covers_dir() / _safe(gid))
    if last_error is not None:
        raise CoverError(str(last_error))
    _miss_path(gid).write_text(time.strftime("%Y-%m-%d"), encoding="utf-8")
    return None


class CoverFetcher:
    """Downloads missing covers one after another in a background thread."""

    def __init__(self, emit: Callable[[dict[str, Any]], None]):
        self._emit = emit
        self._lock = threading.Lock()
        self._thread: Optional[threading.Thread] = None

    def busy(self) -> bool:
        t = self._thread
        return bool(t and t.is_alive())

    def start(self, games: Iterable[dict[str, Any]], force: bool = False,
              fetch: Callable[[str], bytes] = _get) -> int:
        todo = [g for g in games if candidate_urls(g.get("cover_art"))
                and (force or (cached_path(g["id"]) is None and not recently_missed(g["id"])))]
        with self._lock:
            if self.busy() or not todo:
                return 0
            self._thread = threading.Thread(target=self._run, args=(todo, force, fetch), daemon=True,
                                            name="coinblock-covers")
            self._thread.start()
        return len(todo)

    def _run(self, todo: list[dict[str, Any]], force: bool, fetch: Callable[[str], bytes]) -> None:
        got = missing = failed = 0
        for g in todo:
            if force:
                try:
                    _miss_path(g["id"]).unlink()
                except OSError:
                    pass
            try:
                p = fetch_one(g, fetch)
            except Exception:
                failed += 1
                continue
            if p is None:
                missing += 1
            else:
                got += 1
                self._emit({"type": "cover_ready", "game_id": g["id"]})
        self._emit({"type": "covers_done", "fetched": got, "missing": missing, "failed": failed})
