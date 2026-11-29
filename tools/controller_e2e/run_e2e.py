"""End-to-end controller check without real hardware.

    python tools/controller_e2e/wizard_e2e.py   # MarioHub's wizard maps a virtual pad -> saved.json
    python tools/controller_e2e/run_e2e.py      # a plain-SDL 'game' started with MarioHub's env

The 'game' must see the pad as a game controller only with MarioHub's
SDL_GAMECONTROLLERCONFIG, and every N64 input must land on the right SDL control.
"""
import json, os, subprocess, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
from mariohub import controllers
saved = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "saved.json")))
print("== without MarioHub's env ==")
os.environ["PYGAME_HIDE_SUPPORT_PROMPT"] = "1"
r = subprocess.run([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), "game_stub.py")], capture_output=True, text=True)
print(r.stdout or r.stderr[-500:])
print("== launched the way MarioHub launches ==")
env = controllers.launch_env(saved)
print(env["SDL_GAMECONTROLLERCONFIG"].splitlines()[0])
r = subprocess.run([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), "game_stub.py")], env=env, capture_output=True, text=True)
print(r.stdout or r.stderr[-800:])
sys.exit(r.returncode)
