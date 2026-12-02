"""Off-brand / non-standard controllers (cheap USB N64 pads and the like).

Most native ports and recomps read pads through SDL's game controller API.
SDL only treats a DirectInput pad as a "controller" when it has a mapping for
it, so an unknown pad shows up in Windows but does nothing in the game.

SDL also reads extra mappings from the SDL_GAMECONTROLLERCONFIG environment
variable. CoinBlock Launcher uses that: the player maps the pad once in the app (a short
press-each-button wizard), the mapping is saved in state.json under the pad's
SDL GUID, and every game CoinBlock Launcher launches gets it in its environment.
No driver, no virtual pad, no admin rights - so it also works on locked-down
PCs (school, library) where ViGEmBus can't be installed.

Limits: only games that read pads through SDL see the mapping. A game that
only reads XInput still won't (that needs a virtual Xbox pad, i.e. ViGEmBus).

The wizard reads the pad with pygame (which bundles SDL), so button, hat and
axis numbers are exactly the ones SDL in the game will see. pygame is only
imported while the Controllers window is open.
"""
from __future__ import annotations

import os
import threading
import time
from typing import Any, Callable, Optional

# --------------------------------------------------------------------------
# What each N64 input becomes on SDL's standard (Xbox-style) layout.
# Matches the common N64 layout most ports default to:
#   A -> A, B -> X, Z -> left trigger, C buttons -> right stick, stick -> left stick
# --------------------------------------------------------------------------
STEPS: list[tuple[str, str]] = [
    ("a", "Press A"), ("b", "Press B"), ("z", "Press Z (trigger)"),
    ("l", "Press L"), ("r", "Press R"), ("start", "Press START"),
    ("c_up", "Press C-Up"), ("c_down", "Press C-Down"),
    ("c_left", "Press C-Left"), ("c_right", "Press C-Right"),
    ("dpad_up", "Press D-Pad Up"), ("dpad_down", "Press D-Pad Down"),
    ("dpad_left", "Press D-Pad Left"), ("dpad_right", "Press D-Pad Right"),
    ("stick_right", "Push the analog stick fully RIGHT"),
    ("stick_up", "Push the analog stick fully UP"),
]
STICK_KEYS = {"stick_right", "stick_up"}

TARGETS: dict[str, str] = {
    "a": "a", "b": "x", "z": "lefttrigger",
    "l": "leftshoulder", "r": "rightshoulder", "start": "start",
    "dpad_up": "dpup", "dpad_down": "dpdown", "dpad_left": "dpleft", "dpad_right": "dpright",
    # C buttons drive half of the right stick each (SDL: up is negative Y)
    "c_right": "+rightx", "c_left": "-rightx", "c_up": "-righty", "c_down": "+righty",
}
HAT_MASK = {(0, 1): 1, (1, 0): 2, (0, -1): 4, (-1, 0): 8}  # SDL hat bits: up, right, down, left

ENV_VAR = "SDL_GAMECONTROLLERCONFIG"


# --------------------------------------------------------------------------
# Mapping strings (pure functions, unit tested)
# --------------------------------------------------------------------------
def _src(b: dict[str, Any]) -> Optional[str]:
    t = b.get("type")
    if t == "button":
        return f"b{int(b['index'])}"
    if t == "hat":
        mask = HAT_MASK.get(tuple(b.get("value") or ()))
        return f"h{int(b['index'])}.{mask}" if mask else None
    if t == "axis":
        return f"{'+' if b.get('sign', 1) > 0 else '-'}a{int(b['index'])}"
    return None


def _clean_name(name: str) -> str:
    return " ".join(str(name or "Controller").replace(",", " ").split()) or "Controller"


def mapping_body(name: str, bindings: dict[str, Any]) -> str:
    """Everything after the GUID: 'name,a:b2,...,platform:Windows,'."""
    parts = [_clean_name(name)]
    for key, target in TARGETS.items():
        b = bindings.get(key)
        src = _src(b) if b else None
        if src:
            parts.append(f"{target}:{src}")
    sx = bindings.get("stick_right")
    if sx and sx.get("type") == "axis":
        parts.append(f"leftx:a{int(sx['index'])}" + ("~" if sx.get("sign", 1) < 0 else ""))
    sy = bindings.get("stick_up")
    if sy and sy.get("type") == "axis":
        # SDL wants up = negative. Most pads already report up as negative (sign -1).
        parts.append(f"lefty:a{int(sy['index'])}" + ("" if sy.get("sign", -1) < 0 else "~"))
    parts.append("platform:Windows")
    return ",".join(parts) + ","


def guid_variants(guid: str) -> list[str]:
    """The GUID as read, plus copies with the name-CRC and version fields zeroed.

    SDL 2.26+ puts a CRC of the device name in bytes 2-3 and the device version
    in bytes 12-13. Games built on older or newer SDL than CoinBlock Launcher's pygame
    compare those fields differently, so listing all three forms makes the
    mapping match whatever SDL the game was built with.
    """
    g = (guid or "").strip().lower()
    if len(g) != 32 or any(c not in "0123456789abcdef" for c in g):
        return [g] if g else []
    no_crc = g[:4] + "0000" + g[8:]
    no_ver = no_crc[:24] + "0000" + no_crc[28:]
    out: list[str] = []
    for v in (g, no_crc, no_ver):
        if v not in out:
            out.append(v)
    return out


def mapping_lines(guid: str, name: str, bindings: dict[str, Any]) -> list[str]:
    if not bindings:
        return []
    body = mapping_body(name, bindings)
    return [f"{g},{body}" for g in guid_variants(guid)]


def launch_env(saved: dict[str, Any], base: Optional[dict[str, str]] = None) -> Optional[dict[str, str]]:
    """Environment for a game process, or None when there is nothing to add."""
    lines: list[str] = []
    for guid, rec in (saved or {}).items():
        if isinstance(rec, dict):
            lines += mapping_lines(guid, rec.get("name", ""), rec.get("bindings") or {})
    if not lines:
        return None
    env = dict(os.environ if base is None else base)
    existing = env.get(ENV_VAR, "").strip()
    env[ENV_VAR] = "\n".join(([existing] if existing else []) + lines)
    return env


def is_saved(saved: dict[str, Any], guid: str) -> bool:
    keys = {k.lower() for k in (saved or {})}
    return any(v in keys for v in guid_variants(guid))


def available() -> bool:
    try:
        import pygame  # noqa: F401
    except Exception:
        return False
    return True


# --------------------------------------------------------------------------
# Live reader + mapping wizard (one background thread owns pygame/SDL)
# --------------------------------------------------------------------------
AXIS_PRESS = 0.6      # how far an axis must move from rest to count
AXIS_RELEASED = 0.3   # back within this of rest = let go
SETTLE_S = 0.5        # SDL reports 0 for axes until the first HID report: wait before sampling rest
IDLE_TIMEOUT_S = 30   # stop reading pads if the UI stops polling (window closed / crashed)

_SDL_ENV = {
    "SDL_JOYSTICK_ALLOW_BACKGROUND_EVENTS": "1",
    "PYGAME_HIDE_SUPPORT_PROMPT": "1",
}
# Elsewhere SDL needs no window at all. On Windows the real video driver stays: SDL's
# DirectInput pads (what cheap USB N64 pads are) and plug-in detection hang off its hidden
# helper window, and display.init() alone never opens a window.
if os.name != "nt":
    _SDL_ENV["SDL_VIDEODRIVER"] = "dummy"
RESCAN_S = 1.0  # also list pads directly, in case a plug-in event never arrives


def windows_pad_count() -> Optional[int]:
    """How many game controllers Windows itself reports (WinMM, the API behind joy.cpl),
    independent of SDL. None when not on Windows or the call fails."""
    if os.name != "nt":
        return None
    try:
        import ctypes
        from ctypes import wintypes

        class JOYINFOEX(ctypes.Structure):
            _fields_ = [("dwSize", wintypes.DWORD), ("dwFlags", wintypes.DWORD)] + \
                       [(f"f{i}", wintypes.DWORD) for i in range(11)]

        winmm = ctypes.windll.winmm
        n = 0
        for i in range(min(int(winmm.joyGetNumDevs()), 16)):
            info = JOYINFOEX()
            info.dwSize = ctypes.sizeof(JOYINFOEX)
            info.dwFlags = 0xFF  # JOY_RETURNALL
            if winmm.joyGetPosEx(i, ctypes.byref(info)) == 0:  # JOYERR_NOERROR = plugged in
                n += 1
        return n
    except Exception:
        return None


class PadService:
    """Lists connected pads and runs the mapping wizard. Thread-safe; poll() from the UI."""

    def __init__(self, on_mapped: Callable[[str, str, dict[str, Any]], None]):
        self._on_mapped = on_mapped
        self._lock = threading.Lock()
        self._thread: Optional[threading.Thread] = None
        self._stop = threading.Event()
        self._last_poll = 0.0
        self._error = ""
        self._devices: list[dict[str, Any]] = []
        self._wiz: Optional[dict[str, Any]] = None       # running wizard (internal)
        self._cmd: list[tuple[str, Any]] = []             # commands for the worker
        self._result: Optional[dict[str, Any]] = None     # last finished/cancelled wizard
        self._windows_sees: Optional[int] = None

    # ---- public (called from API threads) ----
    def open(self) -> None:
        with self._lock:
            self._last_poll = time.monotonic()
            if self._thread and self._thread.is_alive():
                return
            self._stop.clear()
            self._error = ""
            self._thread = threading.Thread(target=self._run, name="pads", daemon=True)
            self._thread.start()

    def close(self) -> None:
        self._stop.set()

    def begin(self, instance_id: int) -> None:
        self._push(("begin", int(instance_id)))

    def skip(self) -> None:
        self._push(("skip", None))

    def cancel(self) -> None:
        self._push(("cancel", None))

    def poll(self) -> dict[str, Any]:
        with self._lock:
            self._last_poll = time.monotonic()
            running = bool(self._thread and self._thread.is_alive())
            w = self._wiz
            wiz = None
            if w:
                i = w["step"]
                wiz = {
                    "device": w["name"], "step": i + 1, "total": len(STEPS),
                    "prompt": STEPS[i][1] if i < len(STEPS) else "",
                    "phase": w["phase"], "mapped": len(w["bindings"]),
                }
            return {"running": running, "error": self._error, "devices": list(self._devices),
                    "windows_sees": self._windows_sees,
                    "wizard": wiz, "result": self._result}

    # ---- worker ----
    def _push(self, cmd: tuple[str, Any]) -> None:
        with self._lock:
            self._cmd.append(cmd)
            self._last_poll = time.monotonic()

    def _run(self) -> None:
        saved = {k: os.environ.get(k) for k in _SDL_ENV}
        os.environ.update(_SDL_ENV)
        try:
            import pygame
            pygame.display.init()
            pygame.joystick.init()
        except Exception as exc:
            with self._lock:
                self._error = f"Controller support isn't available: {exc}"
            return
        finally:
            # SDL has read them; don't leak them into games CoinBlock Launcher launches later.
            for k, v in saved.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v
        try:
            from pygame._sdl2 import controller as sdl_controller  # type: ignore
            sdl_controller.init()
        except Exception:
            sdl_controller = None

        pads: dict[int, Any] = {}

        def add(index: int) -> None:
            try:
                j = pygame.joystick.Joystick(index)
                j.init()
                if j.get_instance_id() in pads:
                    return
                known = False
                if sdl_controller is not None:
                    try:
                        known = bool(sdl_controller.is_controller(index))
                    except Exception:
                        known = False
                pads[j.get_instance_id()] = (j, known)
            except Exception:
                pass

        last_scan = 0.0
        try:
            while not self._stop.is_set():
                with self._lock:
                    if time.monotonic() - self._last_poll > IDLE_TIMEOUT_S:
                        break
                    cmds, self._cmd = self._cmd, []
                for e in pygame.event.get():
                    if e.type == pygame.JOYDEVICEADDED:
                        add(e.device_index)
                    elif e.type == pygame.JOYDEVICEREMOVED:
                        pads.pop(e.instance_id, None)
                        if self._wiz and self._wiz["id"] == e.instance_id:
                            self._finish(False, "The controller was unplugged.")
                if time.monotonic() - last_scan >= RESCAN_S:
                    last_scan = time.monotonic()
                    try:
                        count = pygame.joystick.get_count()
                    except Exception:
                        count = len(pads)
                    if count > len(pads):
                        for i in range(count):
                            add(i)
                    with self._lock:
                        self._windows_sees = windows_pad_count()
                for name, arg in cmds:
                    self._command(name, arg, pads)
                if self._wiz:
                    self._tick(pads)
                with self._lock:
                    self._devices = [{
                        "id": iid, "name": j.get_name(), "guid": j.get_guid(),
                        "buttons": j.get_numbuttons(), "axes": j.get_numaxes(), "hats": j.get_numhats(),
                        "standard": known,
                    } for iid, (j, known) in pads.items()]
                time.sleep(0.01)
        finally:
            with self._lock:
                self._wiz = None
                self._devices = []
            try:
                pygame.joystick.quit()
                pygame.display.quit()
            except Exception:
                pass

    def _command(self, name: str, arg: Any, pads: dict[int, Any]) -> None:
        if name == "begin":
            if arg not in pads:
                with self._lock:
                    self._result = {"ok": False, "message": "That controller isn't connected any more."}
                return
            j = pads[arg][0]
            with self._lock:
                self._result = None
                self._wiz = {"id": arg, "name": j.get_name(), "guid": j.get_guid(), "step": 0,
                             "phase": "settle", "t0": time.monotonic(), "rest": [], "bindings": {}}
        elif name == "skip" and self._wiz and self._wiz["phase"] in ("listen", "release"):
            with self._lock:
                self._wiz["step"] += 1
                self._wiz["phase"] = "release"
            if self._wiz["step"] >= len(STEPS):
                self._finish(True)
        elif name == "cancel" and self._wiz:
            self._finish(False, "Cancelled.")

    def _tick(self, pads: dict[int, Any]) -> None:
        w = self._wiz
        assert w is not None
        j = pads[w["id"]][0]
        axes = [j.get_axis(i) for i in range(j.get_numaxes())]
        if w["phase"] == "settle":
            if time.monotonic() - w["t0"] >= SETTLE_S:
                with self._lock:
                    w["rest"] = axes
                    w["phase"] = "release"
            return
        rest = w["rest"]
        buttons = [j.get_button(i) for i in range(j.get_numbuttons())]
        hats = [tuple(j.get_hat(i)) for i in range(j.get_numhats())]
        if w["phase"] == "release":
            # wait until everything is let go, so one press never counts for two steps
            idle = (not any(buttons) and all(h == (0, 0) for h in hats)
                    and all(abs(a - r) < AXIS_RELEASED for a, r in zip(axes, rest)))
            if idle:
                with self._lock:
                    w["phase"] = "listen"
            return
        key = STEPS[w["step"]][0]
        stick = key in STICK_KEYS
        # Cheap pads often send the D-pad as an axis pair (up = one half of an axis, down = the
        # other half), so only the exact half already taken is off limits, not the whole axis.
        used_axes = {(b["index"], b.get("sign", 1)) for b in w["bindings"].values() if b["type"] == "axis"}
        if stick:  # the stick needs an axis no button already uses at all
            used_axes |= {(i, s) for (i, _s) in list(used_axes) for s in (1, -1)}
        found: Optional[dict[str, Any]] = None
        if not stick:
            for i, down in enumerate(buttons):
                if down:
                    found = {"type": "button", "index": i}
                    break
            if found is None:
                for i, h in enumerate(hats):
                    if h in HAT_MASK:  # one direction only, never a diagonal
                        found = {"type": "hat", "index": i, "value": list(h)}
                        break
        if found is None:
            best, best_d = None, AXIS_PRESS
            for i, (a, r) in enumerate(zip(axes, rest)):
                d = abs(a - r)
                if d > best_d and (i, 1 if a > r else -1) not in used_axes:
                    best, best_d = i, d
            if best is not None:
                found = {"type": "axis", "index": best, "sign": 1 if axes[best] > rest[best] else -1}
        if found is None:
            return
        with self._lock:
            w["bindings"][key] = found
            w["step"] += 1
            w["phase"] = "release"
        if w["step"] >= len(STEPS):
            self._finish(True)

    def _finish(self, ok: bool, message: str = "") -> None:
        w = self._wiz
        if not w:
            return
        if ok and w["bindings"]:
            try:
                self._on_mapped(w["guid"], w["name"], dict(w["bindings"]))
                message = f"Saved: {w['name']} now works in games CoinBlock Launcher starts."
            except Exception as exc:
                ok, message = False, f"Couldn't save the mapping: {exc}"
        elif ok:
            ok, message = False, "Nothing was mapped."
        with self._lock:
            self._wiz = None
            self._result = {"ok": ok, "message": message}
