"""Run only the loopback reachability test from an already-built iOS sidecar."""
import argparse
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import os
from pathlib import Path
import secrets
import signal
import subprocess
from threading import Thread

from nsh_ios_home_xcode import FOREIGN_ID, TESTS, audit_xctestrun, booted_ios, destination, test_command

CASE = f"{TESTS}/NSHHomeInterruptionTests/testLoopbackReachability"
REPLY = b"NSH_HOME_LOOPBACK_OK"


class ReachabilityHandler(BaseHTTPRequestHandler):
    def setup(self):
        super().setup()
        self.connection.settimeout(2)

    def log_message(self, *_):
        pass

    def do_GET(self):
        matches = self.path == self.server.challenge
        body = REPLY if matches else b""
        self.send_response(200 if matches else 404)
        self.send_header("Content-Type", "text/plain")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if matches:
            self.wfile.write(body)
            self.server.hits += 1
        else:
            self.server.wrong_gets += 1


def stop_child(process):
    for sent_signal in (signal.SIGTERM, signal.SIGKILL):
        try:
            os.killpg(process.pid, sent_signal)
        except ProcessLookupError:
            return
        try:
            process.wait(timeout=5)
            return
        except subprocess.TimeoutExpired:
            continue


def smoke(path, udid, output, timeout=120):
    destination(udid)
    metadata = audit_xctestrun(path)
    if not booted_ios(udid):
        raise ValueError("The audited iOS destination is not booted and available")
    apps = subprocess.check_output(["xcrun", "simctl", "listapps", udid])
    if FOREIGN_ID.encode() in apps:
        raise ValueError("Use the build-only simulator before the NSH development host is installed")
    output.mkdir()
    log = output / "reachability-xcode.log"
    result_bundle = output / "Reachability.xcresult"
    command = test_command(path, udid, result_bundle, case=CASE)
    token = secrets.token_hex(16)
    status = None
    observed_timeout = False
    with HTTPServer(("127.0.0.1", 0), ReachabilityHandler) as server:
        server.challenge = f"/v1/pilot/{token}/reachability"
        server.hits = server.wrong_gets = 0
        env = dict(os.environ, TEST_RUNNER_NSH_HOME_PILOT_RUN_ID=token,
                   TEST_RUNNER_NSH_HOME_PILOT_PORT=str(server.server_port),
                   TEST_RUNNER_NSH_HOME_PILOT_REACHABILITY="1")
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with log.open("w") as file:
                process = subprocess.Popen(
                    command, env=env, stdout=file, stderr=subprocess.STDOUT, start_new_session=True,
                )
                try:
                    status = process.wait(timeout=timeout)
                except subprocess.TimeoutExpired:
                    observed_timeout = True
                    stop_child(process)
                except KeyboardInterrupt:
                    stop_child(process)
                    raise
        finally:
            server.shutdown()
            thread.join()
        hits, wrong_gets = server.hits, server.wrong_gets
    diagnostics = [line.strip().replace(token, "<run-id>") for line in log.read_text(errors="replace").splitlines()
                   if "NSH_HOME_LOOPBACK_ERROR" in line or "NSURLErrorDomain" in line]
    reachable = status == 0 and hits == 1 and not wrong_gets
    report = {
        **metadata, "status": "reachable" if reachable else "unverified",
        "test": CASE, "simulator_udid": udid, "test_exit": status, "timeout": observed_timeout,
        "nsh_host_installed_before_test": False,
        "authenticated_requests": hits, "unexpected_gets": wrong_gets, "diagnostics": diagnostics,
        "xcode_log": str(log), "xcresult": str(result_bundle) if result_bundle.is_dir() else None,
    }
    (output / "reachability.json").write_text(json.dumps(report, indent=2) + "\n")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--xctestrun", type=Path, required=True)
    parser.add_argument("--udid", required=True)
    parser.add_argument("--output", type=Path, required=True, help="New directory for transcript and xcresult")
    parser.add_argument("--timeout", type=int, default=120)
    args = parser.parse_args()
    if not 0 < args.timeout <= 300:
        parser.error("--timeout must be between 1 and 300 seconds")
    report = smoke(args.xctestrun.resolve(strict=True), args.udid, args.output.resolve(), args.timeout)
    print(json.dumps(report, indent=2))
    return 0 if report["status"] == "reachable" else 2


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (ValueError, KeyError, OSError, subprocess.CalledProcessError) as error:
        raise SystemExit(f"iOS Home loopback smoke: {error}")
