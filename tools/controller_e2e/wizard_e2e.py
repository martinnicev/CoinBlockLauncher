"""Part A: CoinBlock Launcher's PadService maps a virtual 'N64' pad through real SDL."""
import json, os, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
from coinblock import controllers
import common
saved = {}
svc = controllers.PadService(lambda g, n, b: saved.update({g: {"name": n, "bindings": b}}))
svc.open(); time.sleep(0.4)
idx, j = common.attach()
time.sleep(0.4)
st = svc.poll(); print("devices:", st["devices"])
dev = st["devices"][0]
svc.begin(dev["id"])
time.sleep(0.05)
sdl = common.sdl
def wait_listen():
    for _ in range(300):
        w = svc.poll()["wizard"]
        if w is not None and w["phase"] == "listen": return
        time.sleep(0.01)
    raise SystemExit("never reached listen: %s" % svc.poll())
def tap(fn_on, fn_off):
    wait_listen(); fn_on(); time.sleep(0.08); fn_off(); time.sleep(0.05)
# user's real config: A=2 B=1 Z=6 L=4 R=5 START=12 Cu=9 Cd=3 Cl=0 Cr=8
for b in [2, 1, 6, 4, 5, 12, 9, 3, 0, 8]:
    tap(lambda b=b: sdl.SDL_JoystickSetVirtualButton(j, b, 1), lambda b=b: sdl.SDL_JoystickSetVirtualButton(j, b, 0))
for h in [1, 4, 8, 2]:
    tap(lambda h=h: sdl.SDL_JoystickSetVirtualHat(j, 0, h), lambda: sdl.SDL_JoystickSetVirtualHat(j, 0, 0))
# stick right
tap(lambda: sdl.SDL_JoystickSetVirtualAxis(j, 0, 30000), lambda: sdl.SDL_JoystickSetVirtualAxis(j, 0, 0))
# stick up, sloppy: drifts right too (this is what broke the old config)
wait_listen()
sdl.SDL_JoystickSetVirtualAxis(j, 0, 22000); sdl.SDL_JoystickSetVirtualAxis(j, 1, -31000)
time.sleep(0.15)
sdl.SDL_JoystickSetVirtualAxis(j, 0, 0); sdl.SDL_JoystickSetVirtualAxis(j, 1, 0)
time.sleep(0.1)
time.sleep(0.3); print("state:", svc.poll()["wizard"], svc.poll()["result"])
svc.close()
json.dump(saved, open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "saved.json"), "w"), indent=1)
print(json.dumps(saved)[:2000])
