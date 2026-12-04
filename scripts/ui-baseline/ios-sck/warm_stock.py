"""Calibrate only the stock Simulator a passing native job already proved."""

import argparse
from datetime import datetime
from hashlib import sha256
import json
import os
from pathlib import Path
import plistlib
import re
import secrets
import subprocess
import sys
from urllib.parse import unquote, urlsplit

from calibrate import (GUEST_BUNDLE, GUEST_RECEIPT, build_guest, capture, close_draw_directory, command,
                       install_guest, launch_guest, read_bounded_file, require, retain_draw_directory,
                       run_calibration, simctl, write_json)
from preflight import inspect
from verify_calibration import DEVICE, DEVICE_TYPE, RUNTIME, SHUTDOWN, UUID_NAME, device_state

BOOTED = 3
DIGEST = re.compile(r"[0-9a-f]{64}")
SHA = re.compile(r"[0-9a-f]{40}")
NUMBER = re.compile(r"[1-9][0-9]*")
EMPTY_GUI = {"applications": [], "windows": []}
WARM_REF = "refs/heads/diagnostic-ios-sck-stock-warm"
DISPLAY_INCLUSION = "main-display-inclusion"
SELECTED = "workflow-device-selected"
CANONICAL = "workflow-device-canonical"
VERDICT = "workflow-canonical-verdict.json"
GUI_BEFORE = "workflow-simulator-windows-before.json"
PRIMARY_FILES = ("result.json", VERDICT, GUI_BEFORE, *(name + ext
                 for name in (SELECTED, CANONICAL) for ext in (".json", ".plist")))


def original(folder, name, limit=65_536):
    raw = read_bounded_file(folder / name, limit)
    require(raw is not None, f"Missing primary or calibration evidence: {name}")
    return raw


def boot_properties(raw, udid, state):
    require(device_state(raw, udid, DEVICE, RUNTIME) == state, "Stock Simulator state changed")
    return plistlib.loads(raw).get("lastBootedAt")


def primary_proof(folder, upload):
    require(all(isinstance(upload.get(name), str) and NUMBER.fullmatch(upload[name])
                for name in ("artifact_id", "run_id", "attempt"))
            and all(isinstance(upload.get(name), str) and SHA.fullmatch(upload[name])
                    for name in ("source", "baseline", "workflow_sha"))
            and isinstance(upload.get("artifact_sha256"), str) and DIGEST.fullmatch(upload["artifact_sha256"])
            and all(isinstance(upload.get(name), str) and 0 < len(upload[name]) <= 128
                    for name in ("job", "runner_name")),
            "The canonical upload or workflow identity is incomplete")
    files = {name: original(folder, name, 2_097_152 if name == "result.json" else 65_536) for name in PRIMARY_FILES}
    before, ready = (json.loads(files[label + ".json"]) for label in (SELECTED, CANONICAL))
    verdict = json.loads(files[VERDICT])
    result = json.loads(files["result.json"])
    udid = ready["uuid"]
    keys = ("uuid", "device", "runtime", "home")
    home = Path(ready["home"])
    require(UUID_NAME.fullmatch(udid) is not None and udid == udid.upper()
            and ready["device"] == DEVICE and ready["runtime"] == RUNTIME and home.is_absolute()
            and str(home).endswith(f"/Library/Developer/CoreSimulator/Devices/{udid}/data")
            and all(before[key] == ready[key] for key in keys)
            and before["state"] == SHUTDOWN and ready["state"] == BOOTED,
            "Canonical verification did not select and boot an exact stock UUID")
    selected_at = boot_properties(files[SELECTED + ".plist"], udid, SHUTDOWN)
    booted_at = boot_properties(files[CANONICAL + ".plist"], udid, BOOTED)
    require(isinstance(booted_at, datetime) and ready["last_booted_at"] == booted_at.isoformat()
            and before["last_booted_at"] == (selected_at.isoformat() if isinstance(selected_at, datetime) else None)
            and (selected_at is None or isinstance(selected_at, datetime) and selected_at < booted_at),
            "The completed primary verification did not prove a new boot of its selected device")
    require(json.loads(files[GUI_BEFORE]) == EMPTY_GUI, "An unrelated Simulator GUI existed before the primary job")
    run, rows = result["run"], result["cases"]
    require(all(verdict[field] == upload[field] for field in
                ("source", "baseline", "run_id", "attempt", "workflow_sha", "job", "runner_name"))
            and verdict["uuid"] == udid
            and verdict["result_sha256"] == sha256(files["result.json"]).hexdigest()
            and (run["platform"], run["mode"], run["checkout"], run["baseline"])
            == ("ios", "verify", upload["source"], upload["baseline"])
            and run["renderer"].endswith(" · " + udid)
            and len(rows) > 0 and len({row["name"] for row in rows}) == len(rows)
            and all(row["status"] == "passed" for row in rows) and not result["issues"]
            and result["counts"] == {"passed": len(rows)} and verdict["passed"] == len(rows),
            "The uploaded primary iOS verification does not match its proved canonical result")
    return ready, files


def stock_boot(info, folder, stage):
    udid, home = info["uuid"], Path(info["home"])
    device_set = Path.home().resolve(strict=True) / "Library/Developer/CoreSimulator/Devices"
    require(home == device_set / udid / "data" and home.is_dir() and home.resolve(strict=True) == home,
            "The stock UUID does not resolve to the current account's device set")
    data = original(home.parent, "device.plist")
    booted_at = boot_properties(data, udid, BOOTED)
    require(isinstance(booted_at, datetime) and booted_at.isoformat() == info["last_booted_at"],
            "The stock Simulator boot changed after canonical verification")
    with (folder / (stage + "-stock.plist")).open("xb") as receipt:
        receipt.write(data)
    return home


def stock_window(budget, folder, binary, stage, app):
    info = json.loads(command(budget, folder, stage, [binary, "--simulator-windows"], 5))
    applications, windows = info["applications"], info["windows"]
    require(len(applications) == len(windows) == 1, "No unique already-visible stock Simulator window")
    application, window = applications[0], windows[0]
    require(application["bundle"] == str(app) and window["title"] == DEVICE
            and type(window["pid"]) is int and window["pid"] == application["pid"] and window["pid"] > 0
            and type(window["id"]) is int and window["id"] > 0
            and len(window["frame"]) == 4 and min(window["frame"][2:]) > 0,
            "The visible GUI is not the expected stock Simulator window")
    return window


def installed_apps(budget, folder, udid, stage):
    simctl(budget, folder, stage, ["listapps", udid])
    data = command(budget, folder, stage + "-json", ["/usr/bin/plutil", "-convert", "json", "-o", "-",
                    folder / (stage + ".stdout")])
    apps = json.loads(data)
    require(isinstance(apps, dict) and all(isinstance(app, dict) for app in apps.values()),
            "The scoped Simulator app inventory is not authoritative")
    return apps


def installed_guest_path(record, home, bundle):
    require(record.get("CFBundleIdentifier") == bundle, "The scoped inventory does not identify the exact bundle")
    locations = []
    for key in ("Path", "Bundle"):
        if key not in record:
            continue
        value = record[key]
        require(isinstance(value, str), "The scoped inventory has an invalid application path")
        if value.startswith("file:"):
            url = urlsplit(value)
            require(url.scheme == "file" and not (url.netloc or url.query or url.fragment),
                    "The installed calibration bundle is not on this device")
            value = unquote(url.path, errors="strict")
        locations.append(Path(value))
    require(locations and all(path == locations[0] for path in locations),
            "The scoped inventory does not locate a unique application bundle")
    path = locations[0]
    require(path.name == "CalibrationGuest.app" and UUID_NAME.fullmatch(path.parent.name)
            and path.parent.parent == home / "Containers/Bundle/Application"
            and path.is_dir() and path.resolve(strict=True) == path,
            "The installed calibration bundle path is outside the canonical device container")
    return path


def scoped_uninstall(budget, folder, info, bundle, documents, fingerprint):
    udid = info["uuid"]
    session = json.loads(original(folder, "warm-stock-session.json"))
    before = json.loads(original(folder, "apps-before-json.stdout", 2_097_152))
    prefix = f"{GUEST_BUNDLE}.r{session['upload']['run_id']}.n"
    require(session["uuid"] == udid and session["bundle"] == bundle
            and re.fullmatch(re.escape(prefix) + "[0-9a-f]{32}", bundle)
            and isinstance(before, dict) and bundle not in before,
            "The requested cleanup bundle was not newly admitted on this stock UUID")
    home = stock_boot(info, folder, "cleanup")
    apps = installed_apps(budget, folder, udid, "cleanup-apps")
    if bundle not in apps:
        write_json(folder / "cleanup-receipt.json", {"uuid": udid, "bundle": bundle, "status": "already-absent"})
        return
    path = installed_guest_path(apps[bundle], home, bundle)
    for name, limit, key in (("Info.plist", 65_536, "plist_sha256"),
                             ("CalibrationGuest", 33_554_432, "executable_sha256")):
        require(sha256(original(path, name, limit)).hexdigest() == fingerprint[key],
                "The installed calibration bundle does not match the original build")
    if documents is not None:
        raw = simctl(budget, folder, "cleanup-guest-container", ["get_app_container", udid, bundle, "data"])
        container = Path(raw.strip())
        require(container == documents.parent and container.resolve(strict=True) == container
                and container.parent == home / "Containers/Data/Application",
                "The installed calibration app container changed")
    stock_boot(info, folder, "cleanup-confirmed")
    simctl(budget, folder, "cleanup-guest", ["uninstall", udid, bundle], 12)
    require(bundle not in installed_apps(budget, folder, udid, "apps-after"),
            "The exact calibration app is still installed")
    write_json(folder / "cleanup-receipt.json", {"uuid": udid, "bundle": bundle, "status": "uninstalled",
                                               "installed_bundle": str(path), **fingerprint})


def warm_guest_callbacks(folder, nonce, supplied_path=None):
    root = folder.parent
    expected = root / GUEST_RECEIPT
    require(supplied_path is None or os.path.abspath(supplied_path) == os.path.abspath(expected),
            "Warm stock calibration requires the canonical archived guest callback receipt")
    payload = original(root, GUEST_RECEIPT, 16_384)
    if os.path.lexists(root / "calibration-proof.json"):
        proof = json.loads(original(root, "calibration-proof.json"))
        callback = proof.get("guest_callback_receipt") if isinstance(proof, dict) else None
        require(isinstance(callback, dict) and proof.get("status") == "calibration-only" and proof.get("nonce") == nonce
                and callback.get("sha256") == sha256(payload).hexdigest(),
                "The archived guest callback receipt does not match the recorded calibration proof")
    return payload


def display_inclusion_receipt(folder, window_frame, first_sha):
    receipt = json.loads(original(folder, "display-inclusion-admission.json", 4096))
    bounds, source = receipt["display_bounds_points"], receipt["source_rect_points"]
    require(receipt["mode"] == DISPLAY_INCLUSION and type(receipt["display_id"]) is int and receipt["display_id"] > 0
            and type(receipt["point_pixel_scale"]) is int and receipt["point_pixel_scale"] == 1
            and len(bounds) == len(source) == 4
            and all(type(v) in (int, float) and 0 <= v < 2**31 and v % 1 == 0 for v in bounds + source)
            and bounds[:2] == [0, 0] and source == window_frame and source[2:] == [300, 668]
            and all(0 <= offset and offset + size <= limit for offset, size, limit in
                    zip(source[:2], source[2:], bounds[2:])),
            "Archived display admission does not describe the whole native main-display window")
    require(DIGEST.fullmatch(first_sha) and receipt["independent_sha256"] == receipt["included_sha256"] == first_sha,
            "Archived display admission does not match the first original full BGRA frame")


def verify_warm_capture(folder, manifest):
    root = folder.parent
    session = json.loads(original(root, "warm-stock-session.json"))
    ready, _ = primary_proof(root / "canonical", session["upload"])
    udid, home = ready["uuid"], ready["home"]
    pre = session["window"]
    nonce = manifest["run"]
    require(session.get("capture_mode") == manifest.get("capture_mode") in (None, DISPLAY_INCLUSION),
            "The archived warm capture source does not match the admitted mode")
    require(session["uuid"] == manifest["udid"] == udid and manifest["runtime"] == RUNTIME
            and manifest["guest_home"] == home and manifest["title"] == DEVICE
            and manifest["window_id"] == pre["id"] and manifest["owner_pid"] == pre["pid"]
            and manifest["window_frame_points"] == pre["frame"] and pre["title"] == DEVICE,
            "The original capture does not match the admitted stock window and boot")
    guest = json.loads(original(root, "guest-launch.json"))
    bundle = session["bundle"]
    expected_bundle = f"{GUEST_BUNDLE}.r{session['upload']['run_id']}.n"
    build = json.loads(original(root, "guest-build.json"))
    apps = json.loads(original(root, "apps-before-json.stdout", 2_097_152))
    documents = Path(guest["documents"])
    require(re.fullmatch(re.escape(expected_bundle) + "[0-9a-f]{32}", bundle)
            and guest["bundle"] == build["bundle"] == bundle and guest["nonce"] == nonce and guest["udid"] == udid
            and type(guest["pid"]) is int and guest["pid"] > 0
            and original(root, "guest-launch.stdout").decode().strip() == f"{bundle}: {guest['pid']}"
            and documents.name == "Documents" and UUID_NAME.fullmatch(documents.parent.name) is not None
            and documents.parent.parent == Path(home) / "Containers/Data/Application"
            and isinstance(apps, dict) and bundle not in apps,
            "The calibration guest was not newly admitted on the selected stock UUID")
    for stage in ("before", "after"):
        at = boot_properties(original(folder, stage + "-device.plist"), udid, BOOTED)
        require(isinstance(at, datetime) and at.isoformat() == ready["last_booted_at"]
                and original(folder, stage + "-home.stdout").decode() == home + "\n",
                "The selected stock boot changed during the original capture")


def adopt_stock(folder, binary, build, budget, primary, upload, *, display_inclusion=False):
    info, files = primary_proof(primary, upload)
    saved = folder / "canonical"
    saved.mkdir()
    for name, raw in files.items():
        (saved / name).write_bytes(raw)
    udid = info["uuid"]
    home = stock_boot(info, folder, "before")
    xcode = Path(command(budget, folder, "developer-dir", ["/usr/bin/xcode-select", "-p"]).strip())
    app = (xcode / "Applications/Simulator.app").resolve(strict=True)
    require(xcode.is_absolute() and app.is_dir() and app.name == "Simulator.app",
            "The current Xcode Simulator is not available")
    window = stock_window(budget, folder, binary, "stock-window-before", app)
    reported = simctl(budget, folder, "stock-home", ["getenv", udid, "HOME"], 15)
    require(reported == str(home) + "\n", "Direct stock HOME differs from the canonical verification")
    nonce = secrets.token_hex(4)
    bundle = f"{GUEST_BUNDLE}.r{upload['run_id']}.n{secrets.token_hex(16)}"
    if display_inclusion:
        guest = build_guest(budget, folder, build, bundle, swift_seconds=75)
    else:
        guest = build_guest(budget, folder, build, bundle)
    build_proof = json.loads(original(folder, "guest-build.json"))
    fingerprint = {key: build_proof.get(key) for key in ("plist_sha256", "executable_sha256")}
    require(build_proof.get("bundle") == bundle
            and all(isinstance(digest, str) and DIGEST.fullmatch(digest) for digest in fingerprint.values()),
            "The calibration app build fingerprint is incomplete")
    require(bundle not in installed_apps(budget, folder, udid, "apps-before"), "The calibration app already exists")
    require(stock_window(budget, folder, binary, "stock-window-install", app) == window,
            "The visible stock Simulator window changed before installation")
    stock_boot(info, folder, "install")
    session = {"upload": upload, "window": window, "uuid": udid, "bundle": bundle}
    if display_inclusion:
        session["capture_mode"] = DISPLAY_INCLUSION
    write_json(folder / "warm-stock-session.json", session)
    documents = None
    draw_directory_fd = None
    try:
        documents = install_guest(budget, folder, udid, home, guest, bundle)
        draw_directory_fd = retain_draw_directory(folder, documents)
        launch_guest(budget, folder, udid, home, guest, nonce, bundle=bundle, documents=documents,
                     observe_draws=draw_directory_fd is not None)
        proof = capture(budget, folder, binary, udid, nonce, window, documents,
                        warm_stock=True, draw_directory_fd=draw_directory_fd, display_inclusion=display_inclusion)
        require(stock_window(budget, folder, binary, "stock-window-after", app) == window,
                "The stock Simulator window changed after capture")
        stock_boot(info, folder, "after")
    except (OSError, ValueError, RuntimeError, KeyError, TypeError, subprocess.TimeoutExpired) as error:
        write_json(folder / "capture-failure.json", {"detail": str(error)})
        raise
    finally:
        budget.begin_cleanup()
        close_draw_directory(draw_directory_fd)
        try:
            scoped_uninstall(budget, folder, info, bundle, documents, fingerprint)
        except (OSError, ValueError, RuntimeError, KeyError, TypeError, subprocess.TimeoutExpired) as error:
            write_json(folder / "cleanup-failure.json", {"detail": str(error)})
            raise
    write_json(folder / "calibration-proof.json", proof)
    return len(proof["all_complete_frames"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--canonical", required=True, type=Path)
    parser.add_argument("--artifact-id", required=True)
    parser.add_argument("--artifact-sha256", required=True)
    parser.add_argument("--source", required=True)
    parser.add_argument("--baseline", required=True)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--main-display-inclusion", action="store_true")
    args = parser.parse_args()
    require(os.environ.get("GITHUB_ACTIONS") == "true" and os.environ.get("GITHUB_REPOSITORY") == "csdog/nsh-foundation"
            and os.environ.get("GITHUB_EVENT_NAME") == "workflow_dispatch" and os.environ.get("GITHUB_REF") == WARM_REF,
            "This optional probe requires the guarded hosted workflow dispatch")
    upload = {"artifact_id": args.artifact_id, "artifact_sha256": args.artifact_sha256.removeprefix("sha256:"),
              "source": args.source, "baseline": args.baseline, "run_id": os.environ.get("GITHUB_RUN_ID"),
              "attempt": os.environ.get("GITHUB_RUN_ATTEMPT"), "workflow_sha": os.environ.get("GITHUB_WORKFLOW_SHA"),
              "job": os.environ.get("GITHUB_JOB"), "runner_name": os.environ.get("RUNNER_NAME")}
    primary = args.canonical.resolve(strict=True)
    primary_proof(primary, upload)
    output = args.output.resolve()
    require(output != primary and primary not in output.parents, "The optional probe needs a separate output directory")
    source_sha = os.environ.get("GITHUB_SHA", "")
    require(SHA.fullmatch(source_sha) is not None, "Missing the dispatched source SHA")
    os.umask(0o077)
    output.mkdir()

    def runner(folder, binary):
        def procedure(folder, binary, build, budget):
            try:
                return adopt_stock(folder, binary, build, budget, primary, upload,
                                   display_inclusion=args.main_display_inclusion)
            except (KeyError, TypeError) as error:
                raise RuntimeError(f"Incomplete warm Simulator evidence: {error}") from error

        return run_calibration(folder, binary, procedure=procedure)

    return inspect(output, source_sha, calibrate=True, calibration_runner=runner)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError, RuntimeError, KeyError, TypeError) as error:
        sys.exit(f"Warm stock calibration unverified: {error}")
