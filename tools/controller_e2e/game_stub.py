"""Part B: a stand-in 'game' - plain SDL2 (no pygame init), started with the env CoinBlock Launcher builds."""
import ctypes, sys, time
import common
sdl = common.sdl; P = ctypes.c_void_p
sdl.SDL_GameControllerOpen.restype = P; sdl.SDL_GameControllerOpen.argtypes = [ctypes.c_int]
sdl.SDL_GameControllerGetButton.argtypes = [P, ctypes.c_int]; sdl.SDL_GameControllerGetButton.restype = ctypes.c_uint8
sdl.SDL_GameControllerGetAxis.argtypes = [P, ctypes.c_int]; sdl.SDL_GameControllerGetAxis.restype = ctypes.c_int16
sdl.SDL_GameControllerName.argtypes = [P]; sdl.SDL_GameControllerName.restype = ctypes.c_char_p
sdl.SDL_GetError.restype = ctypes.c_char_p
assert sdl.SDL_Init(0x200 | 0x2000) == 0, sdl.SDL_GetError()
idx, j = common.attach()
ok = bool(sdl.SDL_IsGameController(idx))
print("SDL sees it as a game controller:", ok)
if not ok: sys.exit(1)
gc = sdl.SDL_GameControllerOpen(idx)
print("name:", sdl.SDL_GameControllerName(gc).decode())
def check(label, setter, reset, getter, want):
    setter(); sdl.SDL_GameControllerUpdate(); v = getter(); reset(); sdl.SDL_GameControllerUpdate()
    good = want(v); print(f"  {'OK ' if good else 'BAD'} {label}: {v}"); return good
B = lambda i: (lambda: sdl.SDL_JoystickSetVirtualButton(j, i, 1), lambda: sdl.SDL_JoystickSetVirtualButton(j, i, 0))
H = lambda h: (lambda: sdl.SDL_JoystickSetVirtualHat(j, 0, h), lambda: sdl.SDL_JoystickSetVirtualHat(j, 0, 0))
X = lambda a, v: (lambda: sdl.SDL_JoystickSetVirtualAxis(j, a, v), lambda: sdl.SDL_JoystickSetVirtualAxis(j, a, 0))
btn = lambda b: (lambda: sdl.SDL_GameControllerGetButton(gc, b))
ax = lambda a: (lambda: sdl.SDL_GameControllerGetAxis(gc, a))
res = [
 check("N64 A  -> A", *B(2), btn(0), lambda v: v == 1),
 check("N64 B  -> X", *B(1), btn(2), lambda v: v == 1),
 check("Z      -> left trigger", *B(6), ax(4), lambda v: v > 30000),
 check("L      -> LB", *B(4), btn(9), lambda v: v == 1),
 check("R      -> RB", *B(5), btn(10), lambda v: v == 1),
 check("START  -> Start", *B(12), btn(6), lambda v: v == 1),
 check("C-Up   -> right stick up", *B(9), ax(3), lambda v: v < -30000),
 check("C-Down -> right stick down", *B(3), ax(3), lambda v: v > 30000),
 check("C-Left -> right stick left", *B(0), ax(2), lambda v: v < -30000),
 check("C-Right-> right stick right", *B(8), ax(2), lambda v: v > 30000),
 check("D-Up", *H(1), btn(11), lambda v: v == 1),
 check("D-Down", *H(4), btn(12), lambda v: v == 1),
 check("D-Left", *H(8), btn(13), lambda v: v == 1),
 check("D-Right", *H(2), btn(14), lambda v: v == 1),
 check("stick right -> left X +", *X(0, 30000), ax(0), lambda v: v > 25000),
 check("stick up    -> left Y - (up)", *X(1, -30000), ax(1), lambda v: v < -25000),
 check("idle -1 axis doesn't hold Z", lambda: None, lambda: None, ax(4), lambda v: v == 0),
]
print(f"{sum(res)}/{len(res)} passed")
sys.exit(0 if all(res) else 1)
