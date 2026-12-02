"""Original Button capture backends and bounded ownership of native tests."""

from contextlib import contextmanager
from io import BytesIO
import json
import os
import re
import signal
import subprocess
import time

from PIL import Image

from native_visual_fixture import ROOT


NSH_CLASS = "NshWindow"
PIXEL_LAUNCHER = "com.google.android.apps.nexuslauncher"
COLD_READY_SECONDS = {"windows": 45 * 60, "android": 25 * 60}
WARM_READY_SECONDS = {"windows": 5 * 60, "android": 4 * 60}
NEXT_READY_SECONDS = 20
FINAL_WAIT_SECONDS = 20


class Unverified(ValueError):
    """Insufficient or incoherent sampling evidence."""


def png_image(data):
    with Image.open(BytesIO(data)) as raw:
        if raw.format != "PNG":
            raise ValueError("Sampler did not receive an original PNG")
        return raw.convert("RGBA")


def png_bytes(image):
    buffer = BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def android_source(device, *, execute=subprocess.check_output):
    command = ["adb", "-s", device, "exec-out", "screencap", "-p"]
    return lambda: execute(command, timeout=5), {"backend": "adb-screencap", "device": device}


def clear_launcher_dialog(device, diagnostics, *, execute=subprocess.check_output):
    if device != "emulator-5554":
        raise ValueError("Launcher recovery requires the managed Android emulator")
    adb = ["adb", "-s", device, "shell"]
    windows = execute([*adb, "dumpsys", "window", "windows"], timeout=3, stderr=subprocess.STDOUT)
    diagnostics.write_bytes(windows)
    focused = re.findall(
        rb"^\s*mCurrentFocus=Window\{[^\r\n]*\bu\d+ +Application Not Responding: ([a-zA-Z0-9_.]+)\}",
        windows, flags=re.MULTILINE,
    )
    if focused != [PIXEL_LAUNCHER.encode("ascii")]:
        return False
    response = execute([*adb, "am", "force-stop", PIXEL_LAUNCHER], timeout=3, stderr=subprocess.STDOUT)
    diagnostics.with_suffix(".force-stop.log").write_bytes(response)
    return True


def select_window(candidates, title):
    eligible = [candidate for candidate in candidates if title is None or candidate["title"] == title]
    if len(eligible) != 1:
        raise ValueError(f"Expected one visible {NSH_CLASS} client (title={title!r}), found {len(eligible)}")
    return eligible[0]


def windows_source(title):
    import ctypes
    from ctypes import wintypes as win

    from desktop_motion import window_capture

    user = ctypes.WinDLL("user32", use_last_error=True)
    user.SetProcessDPIAware()
    callback = ctypes.WINFUNCTYPE(win.BOOL, win.HWND, win.LPARAM)

    def bind(name, result, *args):
        method = getattr(user, name)
        method.argtypes, method.restype = args, result
        return method

    enum = bind("EnumWindows", win.BOOL, callback, win.LPARAM)
    visible = bind("IsWindowVisible", win.BOOL, win.HWND)
    name_of = bind("GetClassNameW", ctypes.c_int, win.HWND, win.LPWSTR, ctypes.c_int)
    title_of = bind("GetWindowTextW", ctypes.c_int, win.HWND, win.LPWSTR, ctypes.c_int)
    owner_of = bind("GetWindowThreadProcessId", win.DWORD, win.HWND, ctypes.POINTER(win.DWORD))

    def owner(hwnd):
        pid = win.DWORD()
        owner_of(hwnd, ctypes.byref(pid))
        return pid.value

    candidates = []

    @callback
    def collect(hwnd, _):
        kind = ctypes.create_unicode_buffer(128)
        name_of(hwnd, kind, len(kind))
        if visible(hwnd) and kind.value == NSH_CLASS:
            heading = ctypes.create_unicode_buffer(1024)
            title_of(hwnd, heading, len(heading))
            candidates.append({"hwnd": hwnd, "pid": owner(hwnd), "title": heading.value})
        return True

    if not enum(collect, 0):
        raise ctypes.WinError(ctypes.get_last_error())
    target = select_window(candidates, title)
    hwnd = target["hwnd"]
    if not target["pid"]:
        raise ValueError("The unique NSH client has no process identity")
    grab_client = window_capture("windows", target["title"], window=hwnd)

    def capture():
        if not visible(hwnd) or owner(hwnd) != target["pid"]:
            raise ValueError("The matched NSH window changed during capture")
        return png_bytes(grab_client())

    return capture, {"backend": "client-printwindow", **target}


def atomic_json(path, data):
    temporary = path.with_suffix(".json.tmp")
    temporary.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)


def wait_for_request(path, child, seconds, *, clock=time.monotonic, pause=time.sleep):
    deadline = clock() + seconds
    while clock() < deadline:
        if child.poll() is not None:
            raise Unverified(f"Native test exited with status {child.returncode} before {path.name}")
        if path.is_file():
            return
        pause(0.025)
    raise Unverified(f"Native test did not write {path.name} within {seconds}s")


def wait_for_native_exit(child):
    try:
        return child.wait(timeout=FINAL_WAIT_SECONDS)
    except subprocess.TimeoutExpired as error:
        raise Unverified(f"Native test did not exit within {FINAL_WAIT_SECONDS}s after capture") from error


def stop_native_runner(child, windows):
    try:
        child.wait(timeout=5)
    except subprocess.TimeoutExpired:
        pass
    if windows:
        if child.poll() is not None:
            return
        # The remaining process tree belongs to this test. Allow the native
        # fixture its ordinary release and exit before ending that tree.
        try:
            subprocess.run(["taskkill.exe", "/PID", str(child.pid), "/T", "/F"],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=5)
        finally:
            child.kill()
    else:
        try:
            os.killpg(child.pid, signal.SIGTERM)
        except ProcessLookupError:
            return
        try:
            child.wait(timeout=3)
        except subprocess.TimeoutExpired:
            pass
        try:
            os.killpg(child.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
    child.wait(timeout=3)


@contextmanager
def native_runner(command, output, diagnostics):
    windows = os.name == "nt"
    options = {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if windows else {"start_new_session": True}
    child = subprocess.Popen(command, cwd=ROOT, stdout=diagnostics, stderr=subprocess.STDOUT, **options)
    result = {}
    try:
        yield child
    except BaseException as error:
        result["capture_error"] = str(error)
        try:
            stop_native_runner(child, windows)
        except (OSError, subprocess.SubprocessError) as cleanup:
            result["cleanup_error"] = str(cleanup)
        raise
    finally:
        atomic_json(output / "native-runner.json", {**result, "returncode": child.poll()})
