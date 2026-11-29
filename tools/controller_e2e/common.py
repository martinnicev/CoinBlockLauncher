"""Shared bits: pygame's own SDL2 loaded with ctypes, and a virtual 'N64' pad
(13 buttons, 3 axes - one idling at -1 - and a hat) that SDL has no mapping for."""
import ctypes, glob, os, pygame
_d = os.path.dirname(pygame.__file__)
LIB = (glob.glob(os.path.join(_d, "SDL2.dll"))                                   # Windows wheel
       or glob.glob(os.path.join(_d, "..", "pygame.libs", "libSDL2-2*.so*")))[0]  # Linux wheel
sdl = ctypes.CDLL(LIB)
P = ctypes.c_void_p
sdl.SDL_JoystickAttachVirtual.argtypes = [ctypes.c_int]*4
sdl.SDL_JoystickOpen.restype = P; sdl.SDL_JoystickOpen.argtypes = [ctypes.c_int]
sdl.SDL_JoystickSetVirtualButton.argtypes = [P, ctypes.c_int, ctypes.c_uint8]
sdl.SDL_JoystickSetVirtualAxis.argtypes = [P, ctypes.c_int, ctypes.c_int16]
sdl.SDL_JoystickSetVirtualHat.argtypes = [P, ctypes.c_int, ctypes.c_uint8]
NAXES, NBUTTONS, NHATS = 3, 13, 1
def attach():
    idx = sdl.SDL_JoystickAttachVirtual(0, NAXES, NBUTTONS, NHATS)  # type UNKNOWN: SDL has no mapping, like a DInput N64 pad
    assert idx >= 0, sdl.SDL_GetError
    j = sdl.SDL_JoystickOpen(idx)
    sdl.SDL_JoystickSetVirtualAxis(j, 2, -32768)   # an axis that idles at -1
    return idx, j
