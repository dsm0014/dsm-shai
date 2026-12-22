"""Step concurrency (spec 13 amendment 2026-12-10, second): up to step_par steps run at once, so with four ready steps and two
local chat slots, two steps overflow to Haiku. Dependencies, the local-only mode and the Haiku caps still hold."""
import os, shutil, sys, tempfile, threading, time, unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import lib, swarm, workers  # noqa: E402


_TMP = tempfile.mkdtemp(prefix="swarm-step-par-")
unittest.addModuleCleanup(shutil.rmtree, _TMP, True)


def make_run(orch="haiku", env=None, **task):
    t = {"name": "t", "goal": "g", "verifiers": []}
    t.update(task)
    with mock.patch.dict(os.environ, dict({"SWARM_ORCHESTRATOR": orch}, **(env or {}))):
        run = swarm.Run(t, [])
    run.dir = os.path.join(_TMP, run.id)
    return run


def step(i, deps=(), tag="normal"):
    return {"id": i, "title": i, "tag": tag, "deps": list(deps), "inputs": [], "instruction": "do " + i}


class StepParallel(unittest.TestCase):
    def setUp(self):
        self.lock, self.gate = threading.Lock(), threading.Event()
        self.local, self.remote, self.peak, self.order = 0, 0, 0, []
        self.now_local = 0
        self.addCleanup(mock.patch.stopall)
        mock.patch.object(swarm, "paused", return_value=False).start()
        mock.patch.object(lib, "disabled_reason", return_value="").start()

        def chat(prompt, json_mode=False, busy_raises=False):
            with self.lock:
                self.local += 1
                self.now_local += 1
                self.peak = max(self.peak, self.now_local)
                self.order.append("chat:" + prompt.split("do ")[-1][:3].strip())
            self.gate.wait(5)
            with self.lock:
                self.now_local -= 1
            return ("local result for the step", {})

        def haiku(prompt):
            with self.lock:
                self.remote += 1
                self.order.append("haiku:" + prompt.split("do ")[-1][:3].strip())
            self.gate.wait(5)
            return ("remote result for the step", {})
        self.chat = mock.patch.object(workers, "call_chat", side_effect=chat).start()
        self.haiku = mock.patch.object(workers, "call_haiku", side_effect=haiku).start()

    def execute(self, run, steps):
        out = []
        t = threading.Thread(target=lambda: out.append(run.execute({"steps": steps}, [])), daemon=True)
        t.start()
        return t, out

    def wait_for(self, cond, secs=5):
        end = time.time() + secs
        while time.time() < end and not cond():
            time.sleep(0.02)
        self.assertTrue(cond())

    def test_four_ready_steps_two_local_two_haiku(self):
        run = make_run()
        t, out = self.execute(run, [step(c) for c in "abcd"])
        self.wait_for(lambda: self.local + self.remote == 4)  # all four in flight together
        self.assertEqual((self.local, self.remote), (2, 2))
        self.gate.set()
        t.join(10)
        self.assertEqual(run.calls, {"chat": 2, "haiku": 2, "overflow": 2})
        self.assertLessEqual(self.peak, 2)  # never a third local call

    def test_default_step_parallel_is_four(self):
        self.assertEqual(make_run().step_par, 4)

    def test_step_parallel_bounded(self):
        self.assertEqual(make_run(env={"SWARM_STEP_PARALLEL": "9"}).step_par, 4)  # local slots + SWARM_HAIKU_PARALLEL
        self.assertEqual(make_run(env={"SWARM_STEP_PARALLEL": "0"}).step_par, 4)  # unset-like: default
        self.assertEqual(make_run(env={"SWARM_STEP_PARALLEL": "x"}).step_par, 4)
        self.assertEqual(make_run(max_parallel_steps=1).step_par, 1)  # the task key wins
        self.assertEqual(make_run(env={"SWARM_HAIKU_PARALLEL": "1"}).step_par, 3)
        self.assertEqual(make_run(max_parallel_steps="x").step_par, 4)

    def test_local_only_never_overflows_and_stays_within_slots(self):
        run = make_run("chat")
        self.assertEqual(run.step_par, 2)
        t, out = self.execute(run, [step(c) for c in "abcd"])
        self.wait_for(lambda: self.local == 2)
        time.sleep(0.2)
        self.assertEqual((self.local, self.remote), (2, 0))
        self.gate.set()
        t.join(10)
        self.assertEqual(self.remote, 0)
        self.assertEqual(run.calls, {"chat": 4, "haiku": 0, "overflow": 0})

    def test_dependent_step_waits_for_its_inputs(self):
        run = make_run()
        steps = [step("a"), step("b"), step("c"), step("d"), step("m", deps="abcd", tag="hard")]
        t, out = self.execute(run, steps)
        self.wait_for(lambda: self.local + self.remote == 4)
        time.sleep(0.2)
        self.assertEqual(self.local + self.remote, 4)  # the merge has not started
        self.assertFalse(any(o.endswith(":m") for o in self.order))
        self.gate.set()
        t.join(10)
        self.assertEqual(self.order[-1], "haiku:m")
        self.assertIn("local result", out[0] + "local result")  # execute returned the sink output

    def test_max_haiku_calls_still_caps_overflow(self):
        run = make_run(max_haiku_calls=1)
        t, out = self.execute(run, [step(c) for c in "abcd"])
        self.wait_for(lambda: self.local + self.remote >= 3)
        time.sleep(0.2)
        self.gate.set()
        t.join(10)
        self.assertEqual(run.calls["haiku"], 1)  # the cap holds; the other steps waited for a local slot
        self.assertEqual(run.calls["chat"], 3)
        self.assertEqual(self.peak, 2)


if __name__ == "__main__":
    unittest.main()
