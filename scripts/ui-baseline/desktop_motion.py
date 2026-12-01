"""Record native desktop animations while the NSH input driver waits for idle."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import csv
from dataclasses import replace
import json
import re
import shutil
import struct
import subprocess
import sys
from threading import Event
import time

from PIL import Image, ImageChops, ImageGrab

from animation import DESKTOP_CASES, TOLERANCE, component_list, drawer_pose, sheet_pose, windows_drawer_pose_gap
from index import write
from motion_samples import thumb_center
from run import ROOT, capture_native, cases, revision


TRANSITIONS = {
    "drawer": (("before", "opening", "open"), ("open", "closing", "settled")),
    "switch": (("before", "toggling-on", "on"), ("on", "toggling-off", "settled")),
    "carousel": (("before", "moving", "settled"),),
    "sheet": (("before", "opening", "open"), ("open", "closing", "settled")),
}


class SheetSamplingGap(RuntimeError):
    """Windows sampled backdrop and panel motion on opposite sides of a gap."""


def window_capture(platform, title, sheet_bitblt=False):
    if platform == "linux":
        info = subprocess.check_output(["xwininfo", "-name", title], text=True)
        x, y, width, height = (
            int(re.search(rf"{name}:\s+(-?\d+)", info)[1])
            for name in ("Absolute upper-left X", "Absolute upper-left Y", "Width", "Height")
        )
        return lambda: ImageGrab.grab(bbox=(x, y, x + width, y + height))

    import ctypes
    from ctypes import wintypes as win

    user = ctypes.WinDLL("user32", use_last_error=True)

    def bind(dll, name, result, *arguments):
        call = getattr(dll, name)
        call.restype = result
        call.argtypes = arguments
        return call

    user.SetProcessDPIAware()
    find = bind(user, "FindWindowW", win.HWND, win.LPCWSTR, win.LPCWSTR)
    client_rect = bind(user, "GetClientRect", win.BOOL, win.HWND, ctypes.POINTER(win.RECT))
    hwnd, rect = find(None, title), win.RECT()
    if not hwnd or not client_rect(hwnd, ctypes.byref(rect)):
        raise RuntimeError(f"Cannot locate the window {title!r}")

    if sheet_bitblt:
        def capture_bitblt(sample):
            sample["bitblt_start_ns"] = time.perf_counter_ns()
            try:
                return ImageGrab.grab(window=hwnd)
            finally:
                sample["bitblt_end_ns"] = time.perf_counter_ns()
        return capture_bitblt

    gdi = ctypes.WinDLL("gdi32", use_last_error=True)
    print_window = bind(user, "PrintWindow", win.BOOL, win.HWND, win.HDC, win.UINT)
    create_dc = bind(gdi, "CreateCompatibleDC", win.HDC, win.HDC)
    delete_dc = bind(gdi, "DeleteDC", win.BOOL, win.HDC)
    create_bitmap = bind(gdi, "CreateDIBSection", win.HBITMAP, win.HDC, win.LPCVOID, win.UINT,
                         ctypes.POINTER(ctypes.c_void_p), win.HANDLE, win.DWORD)
    select = bind(gdi, "SelectObject", win.HGDIOBJ, win.HDC, win.HGDIOBJ)
    delete_bitmap = bind(gdi, "DeleteObject", win.BOOL, win.HGDIOBJ)
    width, height = rect.right, rect.bottom
    # BITMAPINFOHEADER for a top-down 32-bit BGRX DIB.
    info = struct.pack("<IiiHHIIiiII", 40, width, -height, 1, 32, 0, 0, 0, 0, 0, 0)

    def capture(sample=None):
        bits = ctypes.c_void_p()
        dc = create_dc(None)
        if not dc:
            raise ctypes.WinError(ctypes.get_last_error())
        bitmap = create_bitmap(dc, info, 0, ctypes.byref(bits), None, 0)
        try:
            if not bitmap:
                raise ctypes.WinError(ctypes.get_last_error())
            before = select(dc, bitmap)
            try:
                # Match NSH's client-only DWM capture and exclude taskbar overlays.
                if sample is not None:
                    sample["print_window_start_ns"] = time.perf_counter_ns()
                try:
                    printed = print_window(hwnd, dc, 0x1 | 0x2)
                finally:
                    if sample is not None:
                        sample["print_window_end_ns"] = time.perf_counter_ns()
                if not printed:
                    raise ctypes.WinError(ctypes.get_last_error())
                pixels = ctypes.string_at(bits, width * height * 4)
                return Image.frombytes("RGB", (width, height), pixels, "raw", "BGRX")
            finally:
                select(dc, before)
        finally:
            if bitmap:
                delete_bitmap(bitmap)
            delete_dc(dc)

    return capture


def check_bitblt_endpoint(native, desktop, destination):
    desktop.save(destination)
    with Image.open(native) as screenshot:
        if screenshot.size != desktop.size:
            raise RuntimeError(f"BitBlt client size {desktop.size} differs from {native.name}: {screenshot.size}")
        red, green, blue = ImageChops.difference(screenshot.convert("RGB"), desktop.convert("RGB")).split()
    highest = ImageChops.lighter(ImageChops.lighter(red, green), blue)
    threshold, tolerance = TOLERANCE["windows"]
    ratio = sum(highest.histogram()[threshold + 1:]) / (desktop.width * desktop.height)
    if ratio > tolerance:
        raise RuntimeError(f"BitBlt client differs from {native.name} by {ratio:.3%} (limit {tolerance:.1%})")


def capture_transition(platform, title, marker, finish, destination, stopped, sheet_bitblt=False):
    trace = [] if platform == "windows" and destination.parent.name == "sheet" else None

    def sample(kind):
        if trace is None:
            return grab(), None
        row = {"sample": len(trace) + 1, "kind": kind, "status": "capture-error",
               "acquire_start_ns": time.perf_counter_ns()}
        trace.append(row)
        try:
            frame = grab(row)
            row["status"] = "captured"
            return frame, row
        finally:
            row["acquire_end_ns"] = time.perf_counter_ns()

    try:
        while not marker.exists() and not stopped.wait(0.01):
            pass
        if not marker.exists():
            raise RuntimeError(f"Missing start frame for {destination.parent.name}/{destination.stem}")
        grab = window_capture(platform, title, sheet_bitblt)
        region_path = next(destination.parent.glob("region_*.png"), None)
        box = None
        if region_path:
            x, y, width, height = map(int, region_path.stem.split("_")[1:])
            box = (x, y, x + width, y + height)
        frames, times = [], []
        first = time.monotonic()
        last = None
        while not finish.exists() and not stopped.is_set():
            frame, row = sample("poll")
            # Drop identical frames while preserving each distinct pose and timestamp.
            small = frame.crop(box) if box else frame.resize((160, 112), Image.Resampling.BILINEAR)
            changed = last is None or bool(ImageChops.difference(last, small).getbbox())
            if changed:
                frames.append(frame)
                times.append(time.monotonic() - first)
                last = small
            if row is not None:
                row["changed"] = int(changed)
                row["retained_frame"] = len(frames) if changed else ""
            if time.monotonic() - first > 20:
                raise RuntimeError(f"Timed out sampling {destination.parent.name}/{destination.stem}")
            stopped.wait(0.004)
        if finish.exists() and frames:
            frame, row = sample("endpoint")
            frames.append(frame)
            times.append(time.monotonic() - first)
            if row is not None:
                small = frame.crop(box) if box else frame.resize((160, 112), Image.Resampling.BILINEAR)
                row["changed"] = int(bool(ImageChops.difference(last, small).getbbox()))
                row["retained_frame"] = len(frames)
            for native, desktop in ((marker, frames[0]), (finish, frames[-1])):
                if sheet_bitblt:
                    actual = destination.with_name(f"{destination.stem}-captured-{native.name}")
                    check_bitblt_endpoint(native, desktop, actual)
                    continue
                with Image.open(native) as screenshot:
                    if screenshot.size != desktop.size:
                        raise RuntimeError(f"Captured the wrong window size for {native}")
                    expected = screenshot.convert("L").resize((320, 225))
                observed = desktop.convert("L").resize(expected.size)
                if distance(expected, observed) > 4 * expected.width * expected.height:
                    raise RuntimeError(f"The desktop display does not match {native}")
        elif sheet_bitblt:
            raise RuntimeError(f"Missing BitBlt samples or end marker for {destination.stem}")
        return frames, times, destination, box
    finally:
        if trace is not None:
            path = destination.with_name(f"{destination.stem}-grabs.csv")
            with path.open("w", newline="", encoding="utf-8") as file:
                writer = csv.DictWriter(file, (
                    "sample", "kind", "status", "acquire_start_ns", "print_window_start_ns",
                    "print_window_end_ns", "bitblt_start_ns", "bitblt_end_ns",
                    "acquire_end_ns", "changed", "retained_frame",
                ))
                writer.writeheader()
                writer.writerows(trace)


def record(platform, captures, stopped, sheet_bitblt=False):
    title = json.loads((ROOT / "nsh.json").read_text(encoding="utf-8"))["window"]["title"]
    recordings = []
    for case, _, _, settled in captures:
        for start, middle, end in TRANSITIONS[case.name]:
            marker = settled.with_name(f"{start}.png")
            finish = settled.with_name(f"{end}.png")
            destination = settled.with_name(f"{middle}.png")
            recordings.append(capture_transition(platform, title, marker, finish, destination, stopped, sheet_bitblt))
    # Encode after sampling so GIF generation cannot delay the next input.
    sampling_gaps = []
    for recording in recordings:
        try:
            select_middle(*recording, platform)
        except SheetSamplingGap as error:
            sampling_gaps.append(str(error))
    if sampling_gaps:
        raise SheetSamplingGap("\n".join(sampling_gaps))


def distance(a, b):
    return sum(level * count for level, count in enumerate(ImageChops.difference(a, b).histogram()))


def select_sheet_middle(frames, times, destination, platform):
    opening = destination.stem == "opening"
    closed = frames[0 if opening else -1]
    opened = frames[-1 if opening else 0]
    light, _, _ = sheet_pose(closed)
    dark, white, full_edge = sheet_pose(opened)
    dimming = light - dark
    if full_edge is None or dimming < 32:
        raise RuntimeError("Open sheet must have a panel and a dimmed backdrop")

    # The backdrop and the panel use different easing and durations. Rank
    # real poses by backdrop progress and require the panel to still be
    # translated and visibly fading, so a shade change alone cannot pass.
    target = 0.70 if opening else 0.16
    candidates = []
    observed = []
    for i, frame in enumerate(frames[1:-1], 1):
        shade, panel, edge = sheet_pose(frame)
        progress = (light - shade) / dimming
        backdrop_moving = 0.08 < progress < 0.94
        panel_moving = (edge is not None and 2 < edge - full_edge <= frame.width / 20
                        and shade < panel < white - 2)
        observed.append((times[i], progress, backdrop_moving, panel_moving))
        if backdrop_moving and panel_moving:
            candidates.append((abs(progress - target), i))
    if not candidates:
        if platform == "windows":
            ordered = observed if opening else observed[::-1]
            for (first, _, backdrop, panel), (second, progress, _, moving_panel) in zip(ordered, ordered[1:]):
                gap = abs(second - first)
                # A 60 Hz display can render intermediate poses between these
                # two grabs. Both effects were visible, on adjacent samples.
                if 2 / 60 <= gap <= 0.120 and backdrop and not panel and progress >= 0.94 and moving_panel:
                    raise SheetSamplingGap(
                        f"{destination.name}: sampled partial backdrop and moving panel on adjacent "
                        f"frames {gap * 1000:.0f} ms apart without observing both together"
                    )
        raise RuntimeError(f"No translated and fading intermediate sheet frame in {destination}")
    candidates.sort()
    frames[candidates[0][1]].save(destination)
    # Keep a few nearby full-resolution poses for comparison to a reference
    # acquired on a different display tick. Video previews remain diagnostic.
    samples = destination.parent / "samples" / destination.stem
    samples.mkdir(parents=True, exist_ok=True)
    for _, i in candidates[1:4]:
        frames[i].save(samples / f"{i}.png")


def select_middle(frames, times, destination, box, platform):
    preview = [frame.resize((320, 225)) for frame in frames]
    if not preview:
        raise RuntimeError(f"No visible frames for {destination}")
    # Retain the sampled poses for human review even if checkpoint selection fails.
    preview[0].save(destination.with_suffix(".gif"), save_all=True, append_images=preview[1:],
                    duration=[int(1000 * (b - a)) for a, b in zip(times, times[1:])] + [500],
                    loop=0)
    if len(frames) < 3:
        raise RuntimeError(f"No visible animation in {destination}")
    if destination.parent.name == "sheet":
        select_sheet_middle(frames, times, destination, platform)
        return
    if box:
        cropped = [frame.crop(box).convert("L") for frame in frames]
    else:
        cropped = [frame.convert("L") for frame in preview]
    total = distance(cropped[0], cropped[-1])
    if total < 50:
        raise RuntimeError(f"No visible change between the endpoints of {destination}")
    if destination.stem in ("toggling-on", "toggling-off"):
        positions = [thumb_center(frame) for frame in cropped]
        if positions[0] is not None and positions[-1] is not None:
            low, high = sorted((positions[0], positions[-1]))
            middle = (low + high) / 2
            candidates = [(abs(x - middle), i) for i, x in enumerate(positions[1:-1], 1)
                          if x is not None and low + 1 < x < high - 1]
            if candidates:
                frames[min(candidates)[1]].save(destination)
                return
        raise RuntimeError(f"No intermediate thumb position in {destination}")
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
    if platform == "windows" and destination.parent.name == "drawer":
        # Preserve distinct full-resolution poses on both sides of the chosen
        # frame so comparison can match the approved panel and backdrop.
        opened = frames[-1 if destination.stem == "opening" else 0]
        rest, _ = drawer_pose(opened)
        alternative = []
        for i, (frame, score) in enumerate(zip(frames[1:-1], scores)):
            if i == best or min(score) < total * 0.07:
                continue
            pose = drawer_pose(frame)
            if windows_drawer_pose_gap(pose, pose, frame.width, rest) is not None:
                alternative.append(i)
        before = [i for i in alternative if i < best][-3:]
        after = [i for i in alternative if i > best][:3]
        if before or after:
            samples = destination.parent / "samples" / destination.stem
            samples.mkdir(parents=True, exist_ok=True)
            for i in before + after:
                frames[i + 1].save(samples / f"{i + 1}.png")


def capture_motion(platform, captures, sheet_bitblt=False):
    stopped = Event()
    with ThreadPoolExecutor(max_workers=1) as recorder:
        recording = recorder.submit(record, platform, captures, stopped, sheet_bitblt)
        try:
            capture_native(platform, captures, None, motion=True)
        finally:
            stopped.set()
        recording.result()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--platform", choices=("linux", "windows"), required=True)
    parser.add_argument("--case", type=lambda value: component_list(value, DESKTOP_CASES))
    parser.add_argument("--sheet-bitblt", action="store_true", help="Probe Pillow HWND client capture for Windows Sheet")
    args = parser.parse_args()
    if args.sheet_bitblt and (args.platform != "windows" or args.case != ["sheet"]):
        parser.error("--sheet-bitblt requires --platform windows --case sheet")
    output = ROOT / "target" / "ui-motion" / args.platform
    captures = []
    for route in cases():
        if route.name in DESKTOP_CASES and (not args.case or route.name in args.case):
            folder = output / route.name
            folder.mkdir(parents=True, exist_ok=True)
            for marker in folder.glob("region_*.png"):
                marker.unlink()
            for sample in folder.glob("samples/*/*.png"):
                sample.unlink()
            if args.platform == "windows" and route.name == "sheet":
                for endpoint in folder.glob("*-captured-*.png"):
                    endpoint.unlink()
            for phase in DESKTOP_CASES[route.name]:
                (folder / f"{phase}.png").unlink(missing_ok=True)
                (folder / f"{phase}.gif").unlink(missing_ok=True)
                if args.platform == "windows" and route.name == "sheet":
                    (folder / f"{phase}-grabs.csv").unlink(missing_ok=True)
            captures.append((replace(route, state=f"{route.name}-desktop-motion"),
                             "desktop", "light", folder / "settled.png"))
    first_sheet = output / "first-attempt" / "sheet"
    recovered_sheet = False
    try:
        capture_motion(args.platform, captures, args.sheet_bitblt)
    except SheetSamplingGap as error:
        sheet_capture = next(capture for capture in captures if capture[0].name == "sheet")
        folder = sheet_capture[-1].parent
        if first_sheet.exists():
            shutil.rmtree(first_sheet)
        first_sheet.parent.mkdir(exist_ok=True)
        folder.rename(first_sheet)
        (first_sheet / "sampling-gap.txt").write_text(f"{error}\n", encoding="utf-8")
        folder.mkdir()
        print(f"Retrying Windows Sheet capture once: {error}", file=sys.stderr)
        case, size, theme, settled = sheet_capture
        capture_motion(args.platform, [(replace(case, state="sheet-desktop-motion-retry"), size, theme, settled)],
                       args.sheet_bitblt)
        recovered_sheet = True

    report = [f"# {args.platform} animation checkpoints", "", f"Source commit: `{revision(ROOT)}`", ""]
    if args.sheet_bitblt:
        report.extend(["Window capture: Pillow HWND BitBlt", ""])
    if recovered_sheet:
        report.extend(["Windows Sheet was captured again after a sampling gap.",
                       "[Initial sampling evidence](first-attempt/sheet/sampling-gap.txt)", ""])
    for case, _, _, settled in captures:
        report.extend([f"## {case.name}", ""])
        for marker in settled.parent.glob("region_*.png"):
            marker.unlink()
        for phase in DESKTOP_CASES[case.name]:
            path = settled.with_name(f"{phase}.png")
            if not path.is_file():
                raise SystemExit(f"Missing {case.name}/{phase}")
            report.append(f"- [{phase}]({case.name}/{path.name})")
        for start, phase, end in TRANSITIONS[case.name]:
            report.append(f"- [Recorded {phase} frames]({case.name}/{phase}.gif)")
            if args.platform == "windows" and case.name == "sheet":
                report.append(f"- [{phase} window capture times]({case.name}/{phase}-grabs.csv)")
            if args.sheet_bitblt:
                report.append(f"- [{phase} captured start]({case.name}/{phase}-captured-{start}.png)")
                report.append(f"- [{phase} captured end]({case.name}/{phase}-captured-{end}.png)")
        report.append("")
    write(output / "report.md", report)


if __name__ == "__main__":
    main()
