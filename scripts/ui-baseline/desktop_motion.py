"""Record native desktop animations while the NSH input driver waits for idle."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
import json
import re
import subprocess
from threading import Event
import time

from PIL import Image, ImageChops, ImageGrab

from animation import DESKTOP_CASES
from index import write
from run import ROOT, capture_native, cases, revision


TRANSITIONS = {
    "drawer": (("before", "opening", "open"), ("open", "closing", "settled")),
    "switch": (("before", "toggling-on", "on"), ("on", "toggling-off", "settled")),
    "carousel": (("before", "moving", "settled"),),
}


def window_bounds(platform, title):
    if platform == "linux":
        info = subprocess.check_output(["xwininfo", "-name", title], text=True)
        x, y, width, height = (
            int(re.search(rf"{name}:\s+(-?\d+)", info)[1])
            for name in ("Absolute upper-left X", "Absolute upper-left Y", "Width", "Height")
        )
    else:
        import ctypes
        from ctypes import wintypes

        user = ctypes.WinDLL("user32", use_last_error=True)
        user.SetProcessDPIAware()
        user.FindWindowW.argtypes = (wintypes.LPCWSTR, wintypes.LPCWSTR)
        user.FindWindowW.restype = wintypes.HWND
        user.GetClientRect.argtypes = (wintypes.HWND, ctypes.POINTER(wintypes.RECT))
        user.ClientToScreen.argtypes = (wintypes.HWND, ctypes.POINTER(wintypes.POINT))
        hwnd = user.FindWindowW(None, title)
        rect, origin = wintypes.RECT(), wintypes.POINT()
        if not (hwnd and user.GetClientRect(hwnd, ctypes.byref(rect))
                and user.ClientToScreen(hwnd, ctypes.byref(origin))):
            raise RuntimeError(f"Cannot locate the window {title!r}")
        x, y, width, height = origin.x, origin.y, rect.right, rect.bottom
    return x, y, x + width, y + height


def record(platform, captures, stopped):
    title = json.loads((ROOT / "nsh.json").read_text(encoding="utf-8"))["window"]["title"]
    for case, _, _, settled in captures:
        for start, middle, end in TRANSITIONS[case.name]:
            marker = settled.with_name(f"{start}.png")
            while not marker.exists() and not stopped.wait(0.01):
                pass
            if not marker.exists():
                return
            bounds = window_bounds(platform, title)
            region_path = next(settled.parent.glob("region_*.png"), None)
            box = None
            if region_path:
                x, y, width, height = map(int, region_path.stem.split("_")[1:])
                box = (x, y, x + width, y + height)
            frames, times = [], []
            first = time.monotonic()
            last = None
            finish = settled.with_name(f"{end}.png")
            while not finish.exists() and not stopped.is_set():
                frame = ImageGrab.grab(bbox=bounds)
                # Drop identical frames while preserving each distinct pose and timestamp.
                small = frame.crop(box) if box else frame.resize((160, 112), Image.Resampling.BILINEAR)
                if last is None or ImageChops.difference(last, small).getbbox():
                    frames.append(frame)
                    times.append(time.monotonic() - first)
                    last = small
                if time.monotonic() - first > 20:
                    raise RuntimeError(f"Timed out sampling {case.name}/{middle}")
                stopped.wait(0.004)
            if finish.exists() and frames:
                frames.append(ImageGrab.grab(bbox=bounds))
                times.append(time.monotonic() - first)
            if finish.exists() and frames:
                for native, desktop in ((marker, frames[0]), (finish, frames[-1])):
                    with Image.open(native) as screenshot:
                        if screenshot.size != desktop.size:
                            raise RuntimeError(f"Captured the wrong window size for {native}")
                        expected = screenshot.convert("L").resize((320, 225))
                    observed = desktop.convert("L").resize(expected.size)
                    if distance(expected, observed) > 4 * expected.width * expected.height:
                        raise RuntimeError(f"The desktop display does not match {native}")
            select_middle(frames, times, settled.with_name(f"{middle}.png"), box)


def distance(a, b):
    return sum(level * count for level, count in enumerate(ImageChops.difference(a, b).histogram()))


def select_middle(frames, times, destination, box):
    preview = [frame.resize((320, 225)) for frame in frames]
    if not preview:
        raise RuntimeError(f"No visible frames for {destination}")
    # Retain the sampled poses for human review even if checkpoint selection fails.
    preview[0].save(destination.with_suffix(".gif"), save_all=True, append_images=preview[1:],
                    duration=[int(1000 * (b - a)) for a, b in zip(times, times[1:])] + [500],
                    loop=0)
    if len(frames) < 3:
        raise RuntimeError(f"No visible animation in {destination}")
    if box:
        cropped = [frame.crop(box).convert("L") for frame in frames]
    else:
        cropped = [frame.convert("L") for frame in preview]
    total = distance(cropped[0], cropped[-1])
    if total < 50:
        raise RuntimeError(f"No visible change between the endpoints of {destination}")
    if destination.stem == "moving":
        # Both slides have dark text on a light background. Track its left edge
        # so the sample shows a displacement, even after the label has changed.
        visible = [frame.point(lambda value: 255 if value < 110 else 0).getbbox()
                   for frame in cropped]
        start, end = visible[0], visible[-1]
        if start and end:
            movement = [(min(abs(box[0] - start[0]), abs(box[0] - end[0])), i)
                        for i, box in enumerate(visible[1:-1], 1) if box]
            if movement:
                displacement, best = max(movement)
                if displacement >= 3:
                    frames[best].save(destination)
                    return
        raise RuntimeError(f"No moving slide text in {destination}")
    scores = [(distance(frame, cropped[0]), distance(frame, cropped[-1]))
              for frame in cropped[1:-1]]
    best = min(range(len(scores)),
               key=lambda i: abs(scores[i][0] - scores[i][1]) + abs(sum(scores[i]) - total))
    if min(scores[best]) < total * 0.07:
        raise RuntimeError(f"No distinct intermediate frame in {destination}")
    frames[best + 1].save(destination)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--platform", choices=("linux", "windows"), required=True)
    parser.add_argument("--case", choices=tuple(DESKTOP_CASES))
    args = parser.parse_args()
    output = ROOT / "target" / "ui-motion" / args.platform
    captures = []
    for route in cases():
        if route.name in DESKTOP_CASES and args.case in (None, route.name):
            folder = output / route.name
            folder.mkdir(parents=True, exist_ok=True)
            for marker in folder.glob("region_*.png"):
                marker.unlink()
            for phase in DESKTOP_CASES[route.name]:
                (folder / f"{phase}.png").unlink(missing_ok=True)
                (folder / f"{phase}.gif").unlink(missing_ok=True)
            captures.append((replace(route, state=f"{route.name}-desktop-motion"),
                             "desktop", "light", folder / "settled.png"))
    stopped = Event()
    with ThreadPoolExecutor(max_workers=1) as recorder:
        recording = recorder.submit(record, args.platform, captures, stopped)
        try:
            capture_native(args.platform, captures, None, motion=True)
        finally:
            stopped.set()
        recording.result()

    report = [f"# {args.platform} animation checkpoints", "", f"Source commit: `{revision(ROOT)}`", ""]
    for case, _, _, settled in captures:
        report.extend([f"## {case.name}", ""])
        for marker in settled.parent.glob("region_*.png"):
            marker.unlink()
        for phase in DESKTOP_CASES[case.name]:
            path = settled.with_name(f"{phase}.png")
            if not path.is_file():
                raise SystemExit(f"Missing {case.name}/{phase}")
            report.append(f"- [{phase}]({case.name}/{path.name})")
        for _, phase, _ in TRANSITIONS[case.name]:
            report.append(f"- [Recorded {phase} frames]({case.name}/{phase}.gif)")
        report.append("")
    write(output / "report.md", report)


if __name__ == "__main__":
    main()
