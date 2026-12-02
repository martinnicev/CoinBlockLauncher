"""Controller mapping tests (no pad or pygame needed)."""
from __future__ import annotations

import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from coinblock import controllers  # noqa: E402

# A real wizard result from an off-brand USB N64 pad (stick Y fixed to axis 1).
N64 = {
    "a": {"type": "button", "index": 2}, "b": {"type": "button", "index": 1},
    "z": {"type": "button", "index": 6}, "l": {"type": "button", "index": 4},
    "r": {"type": "button", "index": 5}, "start": {"type": "button", "index": 12},
    "c_up": {"type": "button", "index": 9}, "c_down": {"type": "button", "index": 3},
    "c_left": {"type": "button", "index": 0}, "c_right": {"type": "button", "index": 8},
    "dpad_up": {"type": "hat", "index": 0, "value": [0, 1]},
    "dpad_down": {"type": "hat", "index": 0, "value": [0, -1]},
    "dpad_left": {"type": "hat", "index": 0, "value": [-1, 0]},
    "dpad_right": {"type": "hat", "index": 0, "value": [1, 0]},
    "stick_right": {"type": "axis", "index": 0, "sign": 1},
    "stick_up": {"type": "axis", "index": 1, "sign": -1},
}
GUID = "030012ab790000000600000007010000"


class MappingTests(unittest.TestCase):
    def test_body(self):
        body = controllers.mapping_body("Controller", N64)
        self.assertEqual(
            body,
            "Controller,a:b2,x:b1,lefttrigger:b6,leftshoulder:b4,rightshoulder:b5,start:b12,"
            "dpup:h0.1,dpdown:h0.4,dpleft:h0.8,dpright:h0.2,"
            "+rightx:b8,-rightx:b0,-righty:b9,+righty:b3,leftx:a0,lefty:a1,platform:Windows,")

    def test_inverted_axes(self):
        b = {"stick_right": {"type": "axis", "index": 0, "sign": -1},
             "stick_up": {"type": "axis", "index": 1, "sign": 1}}
        body = controllers.mapping_body("Pad", b)
        self.assertIn("leftx:a0~", body)
        self.assertIn("lefty:a1~", body)

    def test_axis_as_button_and_name_cleanup(self):
        body = controllers.mapping_body("Weird, Pad\n", {"z": {"type": "axis", "index": 2, "sign": 1},
                                                          "c_up": {"type": "axis", "index": 3, "sign": -1}})
        self.assertTrue(body.startswith("Weird Pad,"))
        self.assertIn("lefttrigger:+a2", body)
        self.assertIn("-righty:-a3", body)

    def test_guid_variants(self):
        v = controllers.guid_variants(GUID.upper())
        self.assertEqual(v, [GUID, "03000000790000000600000007010000", "03000000790000000600000000000000"])
        self.assertEqual(controllers.guid_variants("03000000790000000600000000000000"),
                         ["03000000790000000600000000000000"])
        self.assertEqual(controllers.guid_variants("bad"), ["bad"])

    def test_launch_env(self):
        self.assertIsNone(controllers.launch_env({}, base={}))
        env = controllers.launch_env({GUID: {"name": "Controller", "bindings": N64}},
                                     base={"PATH": "x", "SDL_GAMECONTROLLERCONFIG": "mine,Pad,a:b0,"})
        lines = env["SDL_GAMECONTROLLERCONFIG"].split("\n")
        self.assertEqual(lines[0], "mine,Pad,a:b0,")
        self.assertEqual(len(lines), 4)
        self.assertTrue(all(l.endswith("platform:Windows,") for l in lines[1:]))
        self.assertEqual(env["PATH"], "x")

    def test_is_saved(self):
        saved = {"03000000790000000600000000000000": {"name": "x", "bindings": N64}}
        self.assertTrue(controllers.is_saved(saved, GUID))
        self.assertFalse(controllers.is_saved(saved, "03000000aaaa00000600000000000000"))


class StateTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="coinblock_pads_")).resolve()
        os.environ["COINBLOCK_HOME"] = str(self.tmp)

    def tearDown(self):
        os.environ.pop("COINBLOCK_HOME", None)
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_round_trip(self):
        from coinblock.state import State
        s = State(self.tmp / "state.json")
        s.set_controller(GUID.upper(), {"name": "Controller", "bindings": N64})
        again = State(self.tmp / "state.json")
        self.assertIn(GUID, again.controllers())
        again.set_controller(GUID, None)
        self.assertEqual(State(self.tmp / "state.json").controllers(), {})


if __name__ == "__main__":
    unittest.main()


class FakePad:
    def __init__(self):
        self.btn = [0] * 13
        self.ax = [0.0, 0.0, -1.0]   # axis 2 idles at -1 (common on cheap pads)
        self.hat = [(0, 0)]

    def get_name(self): return "Controller"
    def get_guid(self): return GUID
    def get_numbuttons(self): return len(self.btn)
    def get_numaxes(self): return len(self.ax)
    def get_numhats(self): return len(self.hat)
    def get_button(self, i): return self.btn[i]
    def get_axis(self, i): return self.ax[i]
    def get_hat(self, i): return self.hat[i]


class WizardTests(unittest.TestCase):
    def test_full_run(self):
        saved = {}
        svc = controllers.PadService(lambda g, n, b: saved.update(guid=g, name=n, bindings=b))
        pad = FakePad()
        pads = {7: (pad, False)}
        svc._command("begin", 7, pads)
        svc._wiz["t0"] -= 1          # skip the settle wait
        svc._tick(pads)              # samples rest (axis 2 at -1 is not a press)

        def press(setter, clear):
            svc._tick(pads)          # release phase -> listen
            setter()
            svc._tick(pads)          # captured
            clear()

        buttons = [2, 1, 6, 4, 5, 12, 9, 3, 0, 8]
        for b in buttons:
            press(lambda b=b: pad.btn.__setitem__(b, 1), lambda b=b: pad.btn.__setitem__(b, 0))
        for h in [(0, 1), (0, -1), (-1, 0), (1, 0)]:
            press(lambda h=h: pad.hat.__setitem__(0, h), lambda: pad.hat.__setitem__(0, (0, 0)))
        # stick right, then the player drifts while pushing up: axis 0 must not be reused
        press(lambda: pad.ax.__setitem__(0, 0.9), lambda: pad.ax.__setitem__(0, 0.0))
        svc._tick(pads)
        pad.ax[0], pad.ax[1] = 0.7, -0.95
        svc._tick(pads)
        self.assertIsNone(svc._wiz)
        b = saved["bindings"]
        self.assertEqual(b["a"], {"type": "button", "index": 2})
        self.assertEqual(b["dpad_left"], {"type": "hat", "index": 0, "value": [-1, 0]})
        self.assertEqual(b["stick_right"], {"type": "axis", "index": 0, "sign": 1})
        self.assertEqual(b["stick_up"], {"type": "axis", "index": 1, "sign": -1})
        self.assertTrue(svc.poll()["result"]["ok"])

    def test_dpad_sent_as_axes(self):
        """Cheap N64 pads: D-pad up/down share one axis, left/right another."""
        saved = {}
        svc = controllers.PadService(lambda g, n, b: saved.update(bindings=b))
        pad = FakePad()
        pad.ax = [0.0, 0.0, -1.0, 0.0, 0.0]
        pads = {7: (pad, False)}
        svc._command("begin", 7, pads)
        svc._wiz["t0"] -= 1
        svc._tick(pads)

        def press(i, v):
            svc._tick(pads)
            pad.ax[i] = v
            svc._tick(pads)
            pad.ax[i] = 0.0

        for b in [2, 1, 6, 4, 5, 12, 9, 3, 0, 8]:
            svc._tick(pads); pad.btn[b] = 1; svc._tick(pads); pad.btn[b] = 0
        for i, v in [(4, -1.0), (4, 1.0), (3, -1.0), (3, 1.0)]:  # up, down, left, right
            press(i, v)
        press(0, 1.0)
        press(1, -1.0)
        self.assertIsNone(svc._wiz)
        b = saved["bindings"]
        self.assertEqual(b["dpad_up"], {"type": "axis", "index": 4, "sign": -1})
        self.assertEqual(b["dpad_down"], {"type": "axis", "index": 4, "sign": 1})
        self.assertEqual(b["dpad_left"], {"type": "axis", "index": 3, "sign": -1})
        self.assertEqual(b["dpad_right"], {"type": "axis", "index": 3, "sign": 1})
        self.assertEqual(b["stick_right"], {"type": "axis", "index": 0, "sign": 1})
        self.assertEqual(b["stick_up"], {"type": "axis", "index": 1, "sign": -1})
        body = controllers.mapping_body("N64", b)
        self.assertIn("dpup:-a4", body)
        self.assertIn("dpdown:+a4", body)
        self.assertIn("leftx:a0", body)

    def test_held_button_waits_for_release(self):
        svc = controllers.PadService(lambda *a: None)
        pad = FakePad()
        pads = {1: (pad, False)}
        svc._command("begin", 1, pads)
        svc._wiz["t0"] -= 1
        svc._tick(pads)
        svc._tick(pads)
        pad.btn[2] = 1
        svc._tick(pads)              # A captured
        svc._tick(pads)              # still held: must not count for B
        self.assertEqual(svc._wiz["phase"], "release")
        self.assertNotIn("b", svc._wiz["bindings"])

    def test_skip_and_cancel(self):
        svc = controllers.PadService(lambda *a: None)
        pad = FakePad()
        pads = {1: (pad, False)}
        svc._command("begin", 1, pads)
        svc._wiz["t0"] -= 1
        svc._tick(pads)
        svc._command("skip", None, pads)
        self.assertEqual(svc._wiz["step"], 1)
        svc._command("cancel", None, pads)
        self.assertIsNone(svc._wiz)
        self.assertFalse(svc.poll()["result"]["ok"])
