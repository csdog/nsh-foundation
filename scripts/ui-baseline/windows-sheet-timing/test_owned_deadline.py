"""Exercise the owned launch gate, external deadline and display restoration."""

from contextlib import ExitStack
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import windows_owned_test
from windows_held_desktop import held_desktop
from windows_owned_test import _Accounting, _Limits, run_owned_native


class OwnedGroup:
    """Linux test surrogate for owned Windows Job assignment and cleanup."""

    def attach(self, process):
        self.pid = process.pid

    def reap(self, deadline):
        try:
            os.killpg(self.pid, signal.SIGKILL)
        except ProcessLookupError:
            return False
        return True

    def close(self):
        pass


def main():
    with TemporaryDirectory(prefix="owned-sheet-test-") as room:
        root = Path(room)
        log = root / "native-deadline.json"
        start = root / "started"
        owned_late = root / "owned-late"
        unrelated_late = root / "unrelated-late"

        deadline = 3 if sys.platform == "win32" else 1

        def child_marker(path):
            return [sys.executable, "-c", "import pathlib,sys,time; time.sleep(float(sys.argv[2])); "
                    "pathlib.Path(sys.argv[1]).touch()", str(path), str(deadline + 0.5)]

        def capture(command, timeout=deadline, *, env=os.environ):
            run_owned_native(command, timeout=timeout, evidence=log, cwd=root, env=env, stdout=None, stderr=None)

        def keep_report():
            return json.loads(log.read_text(encoding="utf-8"))

        def stage(probe, folder, verb):
            if verb == "hold":
                (folder / "original-display.bin").touch()
                return [{"stage": "original", "qpc_hz": 10, "qpc": 1},
                        {"stage": "held", "qpc_hz": 10, "qpc": 2, "dpi": 96}]
            assert verb == "restore" and start.exists() and keep_report()["status"] == "timed-out"
            (folder / "display-restored").touch()
            return [{"stage": "restored"}]

        popen = subprocess.Popen
        unrelated = popen(child_marker(unrelated_late))
        with ExitStack() as mocks:
            if sys.platform != "win32":
                mocks.enter_context(patch("windows_owned_test._OwnedJob", OwnedGroup))
                mocks.enter_context(patch(
                    "windows_owned_test.subprocess.Popen",
                    side_effect=lambda *a, **kw: popen(*a, **kw, start_new_session=True),
                ))
            try:
                with patch("windows_held_desktop.stage", side_effect=stage), held_desktop("probe", root):
                    program = ("import pathlib,subprocess,sys,time; "
                               "subprocess.Popen(sys.argv[2:]); pathlib.Path(sys.argv[1]).touch(); time.sleep(10)")
                    capture([sys.executable, "-c", program, str(start), *child_marker(owned_late)])
            except subprocess.TimeoutExpired:
                pass
            else:
                raise AssertionError("Hung native test escaped its deadline")
            assert keep_report()["cleanup"] == "confirmed" and keep_report()["job_terminated"]
            assert len(list(root.glob("held-desktop-*/display-restored"))) == 1
            assert start.exists()
            assert unrelated.wait(timeout=2) == 0 and unrelated_late.exists() and not owned_late.exists()

            capture([sys.executable, "-c", "pass"])
            assert keep_report()["returncode"] == 0 and keep_report()["cleanup"] == "confirmed"
            try:
                capture([sys.executable, "-c", "raise SystemExit(17)"])
            except subprocess.CalledProcessError as error:
                assert error.returncode == 17 and keep_report()["returncode"] == 17
            else:
                raise AssertionError("Native exit status was swallowed")

            poison = root / "python-startup"
            poison.mkdir()
            startup = root / "startup-ran"
            (poison / "sitecustomize.py").write_text(
                f"from pathlib import Path\nPath({str(startup)!r}).touch()\n", encoding="utf-8",
            )
            poisoned_env = {**os.environ, "PYTHONPATH": str(poison)}
            subprocess.run([sys.executable, "-c", "pass"], env=poisoned_env, timeout=5, check=True)
            assert startup.exists(), "The poisoned environment did not exercise a real startup hook"
            startup.unlink()

            def deny_before_gate(process):
                # Let the interpreter finish without ever sending the nonce.
                process.stdin.close()
                assert process.wait(timeout=5) == 125
                assert not startup.exists(), "A Python startup hook ran before Job assignment"
                raise OSError("Job assignment denied")

            with patch.object(windows_owned_test._OwnedJob, "attach", side_effect=deny_before_gate):
                try:
                    capture(child_marker(owned_late), env=poisoned_env)
                except OSError as error:
                    assert "Job assignment denied" in str(error)
                else:
                    raise AssertionError("Assignment failure launched an uncontrolled native test")
            assert keep_report()["status"] == "not-started" and keep_report()["cleanup"] == "confirmed"

            capture([sys.executable, "-c", "pass"], env=poisoned_env)
            assert startup.exists(), "The assigned native command lost its original environment"

            with patch.object(windows_owned_test._OwnedJob, "reap", side_effect=TimeoutError("Unconfirmed job cleanup")):
                try:
                    capture([sys.executable, "-c", "pass"])
                except TimeoutError:
                    assert keep_report()["cleanup"] == "unconfirmed"
                else:
                    raise AssertionError("Unconfirmed cleanup was swallowed")

        assert not owned_late.exists()


if __name__ == "__main__":
    import ctypes

    if ctypes.sizeof(ctypes.c_void_p) == 8:
        assert ctypes.sizeof(_Limits) == 144 and ctypes.sizeof(_Accounting) == 48
    if sys.platform == "win32" or sys.platform.startswith("linux"):
        main()
        print("Launch gate, run deadline, owned descendants, retained evidence and display restoration passed.")
