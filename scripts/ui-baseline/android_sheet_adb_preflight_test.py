from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from android_input_snapshot import MANAGED, PREFIX
from android_sheet_adb_preflight import probe


BOOT_PATH = "/proc/sys/kernel/random/boot_id"
BOOT = b"00000000-0000-4000-8000-000000000001\n"
LEASE = PREFIX + "a1B2c3D4"
SNAPSHOT = (b"INPUT MANAGER (dumpsys input)\n"
            b"Input Manager Service (Java) State:\n"
            b"  KeyboardLedController: 0 keyboard mic mute lights\n")
FRAMING = r'printf "nsh-shell-stdout\n"; printf "nsh-shell-stderr\n" >&2; exit 23'
MKTEMP = ("shell", "-T", f"umask 077; mktemp {PREFIX}XXXXXXXX")
DUMP = ("shell", "-T", f"test -f {LEASE} && test ! -L {LEASE} || exit 1; "
        f"dumpsys -T 1200 input > {LEASE} 2>&1")
CLEANUP = ("shell", "-T", "rm", "-f", "--", LEASE)


class AndroidSheetAdbPreflightTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.output = Path(temporary.name) / "evidence"
        self.calls = []
        self.responses = {
            ("get-state",): (0, b"device\n", b""),
            ("emu", "avd", "name"): (0, b"nsh-baseline\r\nOK\r\n", b""),
            ("shell", "getprop", "ro.build.version.sdk"): (0, b"35\n", b""),
            ("shell", "getprop", "ro.kernel.qemu"): (0, b"1\n", b""),
            ("shell", "cat", "/sys/devices/system/cpu/online"): (0, b"0-3\n", b""),
            ("shell", "id", "-u"): (0, b"2000\n", b""),
            ("shell", "cat", BOOT_PATH): (0, BOOT, b""),
            ("shell", "-T", "id", "-u"): (0, b"2000\n", b""),
            ("shell", "-T", FRAMING): (23, b"nsh-shell-stdout\n", b"nsh-shell-stderr\n"),
            ("shell", "-T", "id; id -Z; command -v mktemp; ls -ldZ /data/local/tmp; test -w /data/local/tmp"): (
                0, b"uid=2000(shell)\n", b""),
            ("shell", "dumpsys", "input"): (255, b"", b"transport interrupted\n"),
            ("shell", "-T", "dumpsys", "-T", "1200", "input"): (0, SNAPSHOT, b""),
            ("shell", "-T", "cat", BOOT_PATH): (0, BOOT, b""),
            MKTEMP: (0, LEASE.encode() + b"\n", b""),
            DUMP: (0, b"", b""),
            CLEANUP: (0, b"", b""),
        }
        self.snapshot = SNAPSHOT

    def run_probe(self):
        def run(command, *, capture_output, timeout):
            self.assertEqual(command[:3], MANAGED)
            self.assertTrue(capture_output)
            self.assertIn(timeout, (2, 3))
            args = tuple(command[3:])
            self.calls.append(args)
            if args[:2] == ("pull", LEASE):
                Path(args[2]).write_bytes(self.snapshot)
                return subprocess.CompletedProcess(command, 0, b"1 file pulled\n", b"")
            response = self.responses[args]
            if isinstance(response, list):
                response = response.pop(0)
            if isinstance(response, Exception):
                raise response
            return subprocess.CompletedProcess(command, *response)

        with patch("android_sheet_adb_preflight.subprocess.run", side_effect=run):
            return probe(self.output, "abc123")

    def test_full_guest_dump_preserves_failed_direct_and_distinct_shell_streams(self):
        report = self.run_probe()
        self.assertEqual(report["status"], "guest-file-complete")
        self.assertFalse(report["direct_input_complete"])
        self.assertTrue(report["bounded_input_complete"])
        self.assertEqual((self.output / "direct-input.stdout").read_bytes(), b"")
        self.assertEqual((self.output / "direct-input.stderr").read_bytes(), b"transport interrupted\n")
        self.assertEqual((self.output / "shell-v2.stderr").read_bytes(), b"nsh-shell-stderr\n")
        self.assertEqual((self.output / "guest-input.log").read_bytes(), SNAPSHOT)
        self.assertEqual(self.calls[-1], CLEANUP)

    def test_guest_mktemp_preserves_failure_stderr_without_using_a_lease(self):
        error = b"mktemp: synthetic failure\n"
        self.responses[MKTEMP] = (1, b"", error)
        report = self.run_probe()
        self.assertEqual(report["status"], "unverified")
        self.assertEqual(report["commands"]["guest-mktemp"]["returncode"], 1)
        self.assertEqual((self.output / "guest-mktemp.stderr").read_bytes(), error)
        self.assertEqual(self.calls[-1], MKTEMP)

    def test_ambiguous_success_path_is_neither_used_nor_removed(self):
        self.responses[MKTEMP] = (0, b"/data/local/tmp/unexpected\n", b"")
        self.assertEqual(self.run_probe()["status"], "unverified")
        self.assertEqual(self.calls[-1], MKTEMP)

    def test_framing_failure_keeps_read_only_probes_and_never_allocates(self):
        self.responses[("shell", "-T", FRAMING)] = (0, b"merged\n", b"")
        report = self.run_probe()
        self.assertEqual(report["status"], "unverified")
        self.assertTrue(report["bounded_input_complete"])
        self.assertNotIn(MKTEMP, self.calls)

    def test_partial_guest_dump_is_retained_even_when_the_service_times_out(self):
        self.snapshot = SNAPSHOT[:-15]
        self.responses[DUMP] = subprocess.TimeoutExpired(DUMP, 3, b"partial stdout", b"partial stderr")
        report = self.run_probe()
        self.assertEqual(report["status"], "unverified")
        self.assertTrue(report["guest_cleanup"])
        self.assertEqual((self.output / "guest-dump.stderr").read_bytes(), b"partial stderr")
        self.assertEqual((self.output / "guest-input.log.partial").read_bytes(), self.snapshot)
        self.assertFalse((self.output / "guest-input.log").exists())

    def test_guest_reboot_prevents_cleanup_and_completion(self):
        self.responses[("shell", "-T", "cat", BOOT_PATH)] = [
            (0, BOOT, b""), (0, BOOT.replace(b"000001", b"000002"), b"")
        ]
        report = self.run_probe()
        self.assertEqual(report["status"], "unverified")
        self.assertFalse(report["guest_cleanup"])
        self.assertNotIn(CLEANUP, self.calls)


if __name__ == "__main__":
    unittest.main()
