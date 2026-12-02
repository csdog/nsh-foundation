#!/usr/bin/env python3
"""Loopback handshake for the NSH iOS Home pilot. External reviewers authorize evidence."""
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
from math import isfinite
import os
from pathlib import Path
import re
import secrets
import tempfile
import time

FOREGROUND = "runningForeground"
BACKGROUND = {"runningBackground", "runningBackgroundSuspended"}
@dataclass(frozen=True)
class Evidence:
    host: dict
    details: dict


class PendingEvidence(Exception):
    pass


MAX_JSON = 8192


def encode(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def publish_file(path, data):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as file:
        temporary = Path(file.name)
        file.write(data)
    try:
        os.link(temporary, path)
    finally:
        temporary.unlink()


def identity(pid, window, scene):
    if type(pid) is not int or not 0 < pid <= 2**31 - 1:
        raise ValueError("Expected a valid NSH process PID")
    for pointer in (window, scene):
        if not isinstance(pointer, str) or not re.fullmatch(r"0x[0-9a-f]{1,16}", pointer) or int(pointer, 16) == 0:
            raise ValueError("Expected valid original window and scene pointers")
    return {"pid": pid, "window": window, "scene": scene}


class Pilot:
    def __init__(self, parent, marker_dir, verify):
        self.token = secrets.token_hex(16)
        self.root = Path(tempfile.mkdtemp(prefix=f"ios-home-{self.token}-", dir=parent))
        self.marker = marker_dir / f"ios-carousel-resume-{self.token}.txt"
        self.verify = verify
        self.events = (self.root / "events.jsonl").open("x", buffering=1)
        self.step = "start"
        self.first_background = None
        self.observer = None
        self.uptime = -1
        self.issued = set()
        self.host = None
        self.waiting = {}
        self.done = False
        self.success = False

    def log(self, kind, **fields):
        entry = {"kind": kind, "host_monotonic_ns": time.monotonic_ns(), **fields}
        self.events.write(encode(entry).decode() + "\n")

    def apply_event(self, payload):
        if set(payload) != {"event", "state", "observerUptimeSeconds", "observerPID"}:
            raise ValueError("Unexpected observer fields")
        event, state = payload["event"], payload["state"]
        uptime, pid = payload["observerUptimeSeconds"], payload["observerPID"]
        if (not isinstance(event, str) or not isinstance(state, str)
                or type(uptime) not in (int, float) or not isfinite(uptime)
                or uptime < max(0, self.uptime) or type(pid) is not int or not 0 < pid <= 2**31 - 1
                or (self.observer is not None and pid != self.observer)):
            raise ValueError("Invalid state, clock, or changed observer PID")
        running = state == FOREGROUND or state in BACKGROUND
        transitions = {
            "armed": (self.step == "start" and state == FOREGROUND),
            "home-request": (self.step == "armed" and "interrupt" in self.issued and state == FOREGROUND),
            "home-returned": (self.step == "home-request" and running),
            "background-observed": (self.step in ("home-returned", "background-observed") and state in BACKGROUND),
            "activate-request": (self.step == "background-observed" and "resume" in self.issued and state in BACKGROUND),
            "activate-returned": (self.step == "activate-request" and running),
            "foreground-observed": (self.step == "activate-returned" and state == FOREGROUND),
        }
        if not transitions.get(event, False):
            raise ValueError(f"Unexpected observer event {event} after {self.step}")
        self.step, self.observer, self.uptime = event, pid, uptime
        self.log("observer", **payload)
        if event == "background-observed" and self.first_background is None:
            self.first_background = uptime

    def proof(self, stage):
        try:
            result = self.verify(stage, self.host, self.root)
        except PendingEvidence as waiting:
            reason = str(waiting)
            if self.waiting.get(stage) != reason:
                self.log("evidence-pending", stage=stage, reason=reason)
                self.waiting[stage] = reason
            return None
        except Exception as error:
            raise ValueError(f"Independent {stage} evidence verifier failed: {error}") from error
        if not isinstance(result, Evidence):
            raise ValueError("Independent verifier returned no structured evidence")
        host = identity(**result.host)
        if self.host is not None and self.host != host:
            raise ValueError("Verified NSH PID/window/scene changed")
        self.log("evidence-ready", stage=stage, nsh_identity=host, details=result.details)
        return host

    def permit(self, stage):
        expected = {"interrupt": ("armed",), "resume": ("home-returned", "background-observed")}
        if self.step not in expected[stage] or stage in self.issued:
            raise ValueError(f"Unexpected or consumed {stage} permit request")
        if stage == "resume" and (self.first_background is None or self.uptime - self.first_background < 0.40):
            return False
        host = self.proof(stage)
        if host is None:
            return False
        self.host = host
        self.issued.add(stage)
        self.log("permit", stage=stage)
        return True

    def finish_if_approved(self):
        if self.step != "foreground-observed":
            return
        if self.proof("foreground") is None:
            return
        self.log("driver-resume", home_and_visual_recovery="unverified")
        publish_file(self.marker, b"foreground-observed")
        self.done = self.success = True

    def fail(self, reason):
        if self.done:
            return
        self.done = True
        self.log("failed", reason=reason)
        publish_file(self.marker, b"interruption-failed")


class Handler(BaseHTTPRequestHandler):
    def setup(self):
        super().setup()
        self.connection.settimeout(1)

    def log_message(self, *_):
        pass

    def reply(self, status, body=b""):
        self.send_response(status)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Type", "text/plain")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if body:
            self.wfile.write(body)

    def route(self):
        prefix = f"/v1/pilot/{self.server.pilot.token}"
        return self.path.removeprefix(prefix) if self.path.startswith(prefix + "/") else None

    def do_POST(self):
        pilot = self.server.pilot
        if self.route() != "/events" or pilot.done:
            self.reply(404)
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= MAX_JSON or self.headers.get_content_type() != "application/json":
                raise ValueError("Invalid event size or content type")
            payload = json.loads(self.rfile.read(length))
            if not isinstance(payload, dict):
                raise ValueError("Expected an observer object")
            pilot.apply_event(payload)
        except (ValueError, TypeError, OSError, OverflowError) as error:
            pilot.fail(str(error))
            self.reply(409)
            return
        self.reply(204)

    def do_GET(self):
        pilot = self.server.pilot
        route = self.route()
        if route not in ("/permit/interrupt", "/permit/resume") or pilot.done:
            self.reply(404)
            return
        stage = route.rsplit("/", 1)[1]
        try:
            allowed = pilot.permit(stage)
        except (ValueError, TypeError, KeyError, OSError) as error:
            pilot.fail(str(error))
            self.reply(409)
            return
        if allowed:
            self.reply(200, stage.encode())
        else:
            self.reply(204)


def run(marker_dir, run_parent, verify, announce, *, timeout=90, on_poll=None):
    """Serve one fresh run. Only an independent verifier may release a gate."""
    if not isfinite(timeout) or not 0 < timeout <= 300:
        raise ValueError("Use a positive timeout of at most 300 seconds")
    pilot = Pilot(run_parent, marker_dir, verify)
    with pilot.events, HTTPServer(("127.0.0.1", 0), Handler) as server:
        server.pilot = pilot
        server.timeout = 0.10
        announce({"run_id": pilot.token, "port": server.server_port,
                  "run_dir": str(pilot.root), "marker_name": pilot.marker.name})
        deadline = time.monotonic() + timeout
        try:
            while not pilot.done and time.monotonic() < deadline:
                server.handle_request()
                pilot.finish_if_approved()
                if not pilot.done and on_poll is not None:
                    on_poll(pilot.step)
        except (OSError, ValueError, TypeError, KeyError, KeyboardInterrupt) as error:
            pilot.fail(str(error))
        if not pilot.done:
            pending = ", ".join(f"{stage}: {reason}" for stage, reason in pilot.waiting.items())
            pilot.fail("Coordinator deadline expired" + (f" ({pending})" if pending else ""))
        return 0 if pilot.success else 2
