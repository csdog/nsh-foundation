"""Plan, compare and publish NSH animation checkpoints."""

import argparse
import json
import os
from pathlib import Path
import re
import shutil
from statistics import median
import subprocess
from tempfile import TemporaryDirectory

from PIL import Image, ImageChops, ImageFilter
from index import PLATFORMS, write
from publish import BASELINE_REMOTE, LABEL, SHA

WEB_CASES = {
    "drawer-normal": ("before", "opening-first", "opening-middle", "reversing", "closed", "settled-open"),
    "drawer-reduced": ("before", "opening-first", "opening-middle", "reversing", "closed", "settled-open"),
    "switch-normal": ("off", "on-first", "on-middle", "reverse-first", "reverse-middle", "settled-off", "settled-on"),
    "switch-reduced": ("off", "on"),
    "carousel-normal": ("before", "held-first", "held-later", "settled"),
    "sheet-normal": ("before", "opening-first", "opening-middle", "open", "closing", "settled", "reversing"),
    "sheet-reduced": ("before", "open", "settled"),
}
DESKTOP_CASES = {
    "drawer": ("before", "opening", "open", "closing", "settled"),
    "switch": ("before", "toggling-on", "on", "toggling-off", "settled"),
    "carousel": ("before", "moving", "settled"),
    "sheet": ("before", "opening", "open", "closing", "settled"),
}
CASES = {
    "web": WEB_CASES,
    "linux": DESKTOP_CASES,
    "windows": DESKTOP_CASES,
    "android": {
        **{name: ("before", "released", "settled") for name in ("drawer", "carousel")},
        "carousel-last-edge": ("before", "settled"),
        "carousel-nested": ("before", "released", "inner-settled", "settled"),
        "sheet": ("before", "opening", "settled"),
        "sheet-close": ("before", "closing", "settled"),
        "switch-normal": ("before", "toggling-on", "on", "toggling-off", "settled"),
        "switch-reduced": ("before", "on", "settled"),
    },
    "ios": {
        **{name: ("before", "held", "released", "settled") for name in ("drawer", "carousel")},
        "carousel-last-edge": ("before", "settled"),
        "carousel-nested": ("before", "held", "released", "inner-settled", "settled"),
        "sheet": ("before", "opening", "settled"),
        "sheet-close": ("before", "closing", "settled"),
        "switch-normal": ("before", "toggling-on", "on", "toggling-off", "settled"),
        "switch-reduced": ("before", "on", "settled"),
    },
}

ANDROID_DRAWER_CANCEL_CHECKPOINTS = {
    "drawer-cancel": ("before", "held-display", "settled"),
    "drawer-cancel-up": ("before", "held-display", "settled"),
    "drawer-cancel-no-move": ("before", "held-display", "settled"),
}

# An initial review can record these components before a reference exists.
# Automatic verification enrolls them per platform when their PNGs are published.
OPTIONAL_COMPONENTS = {platform: {"sheet"} for platform in CASES}
for _platform in ("android", "ios"):
    OPTIONAL_COMPONENTS[_platform].update(("switch", "carousel-last-edge", "carousel-nested"))
# Native checkpoint positions and antialiasing can vary across simulator runs.
TOLERANCE = {
    "web": (8, 0.005), "linux": (8, 0.005), "windows": (8, 0.005),
    "android": (22, 0.03), "ios": (22, 0.03),
}


WINDOWS_SHEET_CLOSE = {"sheet-close": ("open", "closing", "settled")}
WINDOWS_SHEET_CLOSE_REVIEW_REF = "refs/heads/baseline-windows-sheet-close-review"
WINDOWS_SHEET_CLOSE_REVIEW_BASELINE = "f8ae856f9215bd02ba9e4115f83e674db2ccdb0b"


def selected_cases(cases, selectors):
    groups = set(selectors or ()).difference(cases)
    return [case for case in cases
            if not selectors or case in selectors or case.split("-")[0] in groups]


def selection(platform, component):
    return {case: CASES[platform][case]
            for case in selected_cases(CASES[platform], component.split(",") if component else ())}


def component_list(value, supported):
    selected = [item.strip() for item in value.split(",")]
    invalid = set(selected).difference(supported)
    if invalid:
        raise argparse.ArgumentTypeError(f"Unknown motion component(s): {', '.join(sorted(invalid))}")
    return selected


def plan():
    mode = os.environ["MODE"]
    scope = os.environ["PLATFORM"]
    component = ",".join(item.strip() for item in os.environ["COMPONENT"].split(","))
    explicit_windows_close = scope == "windows" and "sheet-close" in component.split(",")
    close_review = (explicit_windows_close and mode == "review" and os.environ["GITHUB_REF"] in (
        "refs/heads/main", WINDOWS_SHEET_CLOSE_REVIEW_REF,
    ))
    close_verify = (explicit_windows_close and mode == "verify" and os.environ["GITHUB_REF"] in (
        "refs/heads/main", "refs/heads/baseline-windows-sheet-close-verify",
    ))
    if explicit_windows_close and (component != "sheet-close" or not (close_review or close_verify)
                                   or os.environ["GITHUB_EVENT_NAME"] != "workflow_dispatch"
                                   or not SHA.fullmatch(os.environ["BASELINE_REVISION"])):
        raise SystemExit("Windows Sheet close requires explicit close-only review or verification with a full baseline SHA")
    if close_review and os.environ["BASELINE_REVISION"] != WINDOWS_SHEET_CLOSE_REVIEW_BASELINE:
        raise SystemExit("Windows Sheet close review requires its fixed published baseline revision")
    if mode == "publish" and os.environ["GITHUB_REF"] != "refs/heads/main":
        raise SystemExit("Publish animations from source main")
    requested = set()
    if os.environ["GITHUB_EVENT_NAME"] == "pull_request_target":
        payload = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text())
        for label in payload["pull_request"]["labels"]:
            match = LABEL.fullmatch(label["name"])
            if match:
                target, name = match.groups()
                matches = [(platform, name) for platform in CASES
                           if (not target or target == platform) and selection(platform, name)]
                if not matches:
                    print(f"::notice::No animation checkpoints for {label['name']}. "
                          "Static baseline publication is handled by NSH UI baseline.")
                requested.update(matches)
    else:
        requested.update((platform, component) for platform in CASES if scope in ("all", platform))
    entries = []
    for platform, name in sorted(requested):
        if selection(platform, name) or (platform == "windows" and explicit_windows_close):
            tag = f"{platform}-{name}" if name else platform
            entries.append(dict(platform=platform, component=name, tag=tag))
    if not entries and os.environ["GITHUB_EVENT_NAME"] != "pull_request_target":
        raise SystemExit("No animation cases match the selection")

    pin = os.environ["BASELINE_REVISION"]
    if entries and not pin:
        pin = subprocess.check_output(
            ["git", "ls-remote", "--exit-code", BASELINE_REMOTE, "refs/heads/main"], text=True,
        ).split()[0]
    if entries and not SHA.fullmatch(pin):
        raise SystemExit("A full animation baseline revision is required")
    if mode == "verify" and (scope == "all" or not component):
        # Inspect paths without downloading baseline images.
        with TemporaryDirectory() as repo:
            subprocess.run(["git", "init", "--quiet", repo], check=True)
            subprocess.run(["git", "-C", repo, "fetch", "--quiet", "--depth=1",
                            "--filter=blob:none", BASELINE_REMOTE, pin], check=True)
            published = set(subprocess.check_output(
                ["git", "-C", repo, "ls-tree", "-r", "--name-only", f"{pin}:animations"],
                text=True,
            ).splitlines())
        present_platforms = {path.split("/", 1)[0] for path in published}
        for entry in entries:
            platform = entry["platform"]
            if entry["component"]:
                continue
            available = [case for case, phases in CASES[platform].items()
                         if not OPTIONAL_COMPONENTS[platform].intersection((case, case.split("-")[0]))
                         or any(f"{platform}/{case}/{phase}.png" in published for phase in phases)]
            entry["selection"] = ",".join(available)
        if scope == "all":
            entries = [entry for entry in entries
                       if entry["platform"] not in ("linux", "windows")
                       or entry["platform"] in present_platforms]
    for entry in entries:
        entry.setdefault("selection", entry["component"])
        if close_review:
            entry["windows_close_review"] = True
    matrix = [dict(entry, capture=run) for entry in entries
              for run in (("first", "repeat") if mode != "verify" else ("first",))]
    with open(os.environ["GITHUB_OUTPUT"], "a") as output:
        for key, value in {"resolve": pin, "count": len(entries), "mode": mode,
                           "matrix": json.dumps({"include": matrix}),
                           "cases": json.dumps({"include": entries})}.items():
            print(f"{key}={value}", file=output)


def drawer_pose(image):
    width, height = image.size
    gray = image.convert("L")
    shade = median(gray.crop((width // 32, height // 8, width // 3, height // 6)).get_flattened_data())
    edges = []
    for y in (height // 4, height // 3, height // 2):
        row = gray.crop((width // 2, y, width, y + 1)).tobytes()
        edge = next((x for x in range(len(row) - 7) if min(row[x:x + 8]) >= 244), None)
        if edge is not None:
            edges.append(width // 2 + edge)
    return (int(median(edges)) if len(edges) >= 2 else width), shade


def windows_drawer_pose_gap(left, right, width, rest):
    edge_a, shade_a = left
    edge_b, shade_b = right
    panel_width = width - rest
    span = width - max(edge_a, edge_b) - 8
    edge_gap, shade_gap = abs(edge_a - edge_b), abs(shade_a - shade_b)
    if (span < 40 or min(edge_a, edge_b) <= rest + panel_width * 0.08
            or edge_gap > panel_width * 0.25 or shade_gap > 32):
        return None
    return max(edge_gap / (panel_width * 0.25), shade_gap / 32)


def drawer_card_border(image, edge):
    # The delivery cards have a straight border 16 px inside the panel on
    # the Windows fixture. Measure where that stroke's coverage is centered
    # independently of the outer shadow and the moving text.
    gray = image.convert("L")
    top, bottom = image.height * 13 // 100, image.height * 64 // 100
    columns = range(14, 20)
    ink = [sum(255 - value for value in gray.crop((edge + x, top, edge + x + 1, bottom)).get_flattened_data())
           for x in columns]
    total = sum(ink)
    if total < (bottom - top) * 8 or max(a + b for a, b in zip(ink, ink[1:])) < total * 0.80:
        return None
    return sum(x * amount for x, amount in zip(columns, ink)) / total


def align_windows_drawer(left, right, open_frame):
    """Compare the visible panel at matching coordinates during a native slide."""
    with Image.open(open_frame) as open_drawer:
        rest, _ = drawer_pose(open_drawer)
    width, height = left.size
    left_pose, right_pose = drawer_pose(left), drawer_pose(right)
    if windows_drawer_pose_gap(left_pose, right_pose, width, rest) is None:
        return None
    edge_a, edge_b = left_pose[0], right_pose[0]
    span = width - max(edge_a, edge_b) - 8
    border_a, border_b = drawer_card_border(left, edge_a), drawer_card_border(right, edge_b)
    offset = 0.0
    if border_a is not None and border_b is not None:
        # The outer edge is quantized to a pixel while the interior stroke
        # can land between pixels. Register both crops at the same fractional
        # position using the stroke, with at most one pixel of correction.
        measured = border_b - border_a
        if abs(measured) <= 1:
            offset = measured
    # At fractional offsets DirectWrite rasterizes the same glyphs differently.
    panels = []
    for frame, edge, shift in ((left, edge_a, -offset / 2), (right, edge_b, offset / 2)):
        x = edge + 12
        if shift:
            panel = frame.transform((span - 12, height - 40), Image.Transform.AFFINE,
                                    (1, 0, x + shift, 0, 1, 20), Image.Resampling.BICUBIC)
        else:
            panel = frame.crop((x, 20, edge + span, height - 20))
        panels.append(panel.filter(ImageFilter.GaussianBlur(0.75)))
    return *panels, (edge_b + 12, 20)


def sheet_pose(image, edge_start=None, *, edge_contrast=5):
    """Measure the backdrop and the sliding panel in the light Sheet fixture."""
    gray = image.convert("L")
    width, height = gray.size
    if edge_start is None:
        edge_start = width // 2
    backdrop = median(gray.crop((width // 24, height // 8, width // 5, height // 6)).get_flattened_data())
    panel = median(gray.crop((width * 7 // 8, height // 2, width * 15 // 16,
                              height * 5 // 8)).get_flattened_data())
    edges = []
    span = max(2, width // 100)
    for row_index in (height * 24 // 100, height * 32 // 100, height * 53 // 100, height * 65 // 100):
        row = gray.crop((edge_start, row_index, width, row_index + 1)).tobytes()
        edge = next((i + edge_start for i in range(len(row) - span + 1)
                     if min(row[i:i + span]) >= backdrop + edge_contrast), None)
        if edge is not None:
            edges.append(edge)
    return backdrop, panel, median(edges) if len(edges) >= 3 else None


def match_sheet_sample(reference, selected):
    """Use the recorded candidate nearest the reference pose, without modifying its pixels."""
    reference_shade, reference_panel, reference_edge = sheet_pose(reference)
    if reference_edge is None:
        return selected
    nearest = (float("inf"), selected)
    for path in recorded_samples(selected):
        with Image.open(path) as frame:
            if frame.size != reference.size:
                continue
            shade, panel, edge = sheet_pose(frame)
        if edge is not None:
            distance = abs(shade - reference_shade) + abs(panel - reference_panel) + abs(edge - reference_edge)
            if distance < nearest[0]:
                nearest = (distance, path)
    return nearest[1]


def recorded_samples(selected):
    return (selected, *sorted(selected.parent.glob(f"samples/{selected.stem}/*.png")))


def match_windows_drawer_sample(reference, selected, open_frame):
    with Image.open(open_frame) as opened:
        rest, _ = drawer_pose(opened)
    pose = drawer_pose(reference)
    nearest = (float("inf"), selected)
    for path in recorded_samples(selected):
        with Image.open(path) as frame:
            if frame.size != reference.size:
                continue
            gap = windows_drawer_pose_gap(pose, drawer_pose(frame), frame.width, rest)
        if gap is not None and gap < nearest[0]:
            nearest = (gap, path)
    return nearest[1]


def compare(platform, component, reference, candidate, output):
    cases = (WINDOWS_SHEET_CLOSE if platform == "windows" and component == "sheet-close"
             else selection(platform, component))
    if not cases:
        raise SystemExit(f"No animation cases match {component!r} on {platform}")
    output.mkdir(parents=True, exist_ok=True)
    rows = ["# 动画逐帧比对", "", "| 用例 | 阶段 | 差异 |", "| --- | --- | --- |"]
    failed, differences = 0, []
    for case, phases in cases.items():
        for phase in phases:
            threshold, tolerance = TOLERANCE[platform]
            if platform in ("linux", "windows") and case == "drawer" and phase in ("opening", "closing"):
                # A one-frame offset shifts the panel edge and changes the full-window dimming.
                threshold, tolerance = 22, 0.06
            rel = Path(case) / f"{phase}.png"
            a, b = reference / rel, candidate / rel
            if not a.is_file() or not b.is_file():
                rows.append(f"| {case} | {phase} | 缺少截图 |")
                failed += 1
                continue
            with Image.open(a) as left:
                left = left.convert("RGB")
            preferred = b
            drawer_anchor = None
            if platform == "windows" and case == "drawer" and phase in ("opening", "closing"):
                anchor = reference / case / "open.png"
                if anchor.is_file():
                    drawer_anchor = anchor
                    b = match_windows_drawer_sample(left, b, anchor)
            if (platform in ("linux", "windows") and case == "sheet" and phase in ("opening", "closing")
                    or platform == "windows" and case == "sheet-close" and phase == "closing"):
                b = match_sheet_sample(left, b)
            with Image.open(b) as right:
                right = right.convert("RGB")
            if left.size != right.size:
                rows.append(f"| {case} | {phase} | 尺寸不同 |")
                failed += 1
                continue
            compare_left, compare_right = left, right
            mask_origin = (0, 0)
            pose_missing = False
            if drawer_anchor is not None:
                aligned = align_windows_drawer(left, right, drawer_anchor)
                if aligned is None:
                    pose_missing = True
                else:
                    compare_left, compare_right, mask_origin = aligned
            red, green, blue = ImageChops.difference(compare_left, compare_right).split()
            maximum = ImageChops.lighter(ImageChops.lighter(red, green), blue)
            mask = maximum.point(lambda level: 255 if level > threshold else 0)
            ratio = mask.histogram()[255] / (compare_left.width * compare_left.height)
            result = f"{ratio:.3%}"
            if b != preferred:
                result += f" · 匹配采样帧 {b.relative_to(candidate).as_posix()}"
            if pose_missing or ratio > tolerance:
                failed += 1
                diff = output / rel
                diff.parent.mkdir(parents=True, exist_ok=True)
                review = Image.new("RGB", (left.width * 3, left.height))
                review.paste(left, (0, 0))
                review.paste(right, (left.width, 0))
                overlay = right.copy()
                overlay.paste(Image.new("RGB", mask.size, "magenta"), mask_origin, mask)
                review.paste(overlay, (left.width * 2, 0))
                review.thumbnail((1800, 900))
                review.save(diff)
                differences.append(review)
                result = f"[{'面板或遮罩超出中间帧容差' if pose_missing else result}]({rel.as_posix()})"
            rows.append(f"| {case} | {phase} | {result} |")
    if differences:
        preview = differences[0]
        preview.save(output / "comparison.gif", save_all=True, append_images=differences[1:],
                     duration=250, loop=0)
        rows.extend(["", "[差异帧预览](comparison.gif)"])
    write(output / "report.md", rows)
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as file:
            file.write("\n".join(rows) + "\n")
    return int(bool(failed))


def index(root, provenance=""):
    path = root / "animations"
    rows = ["# 动画基准", "", "关键帧来自已审核的确定性采样或原生录屏。", "",
            "| 平台 | 用例 | 检查点 |", "| --- | --- | --- |"]
    pages = []
    for platform, cases in CASES.items():
        if platform == "android":
            cases = {**cases, **ANDROID_DRAWER_CANCEL_CHECKPOINTS}
        elif platform == "windows":
            cases = {**cases, **WINDOWS_SHEET_CLOSE}
        for case, phases in cases.items():
            folder = path / platform / case
            if not all((folder / f"{phase}.png").is_file() for phase in phases):
                continue
            rows.append(f"| {PLATFORMS[platform]} | [{case}](./{platform}/{case}/Index.md) | {len(phases)} |")
            page = folder / "Index.md"
            if not page.exists():
                pages.append(write(page, [
                    f"# {PLATFORMS[platform]} · {case}", "", "[返回动画索引](../../Index.md)", "",
                    provenance, "", "| 阶段 | 基准帧 |", "| --- | --- |",
                    *[f"| {phase} | ![{phase}](./{phase}.png) |" for phase in phases],
                ]))
    pages.append(write(path / "Index.md", rows))
    return pages


def latest_motion_report(reports, name):
    attempts = []
    for folder in reports.glob(f"{name}-attempt-*"):
        match = re.fullmatch(rf"{re.escape(name)}-attempt-([1-9][0-9]*)", folder.name)
        if match and folder.is_dir():
            attempts.append((int(match[1]), folder))
    return max(attempts, default=(0, reports / name))[1]


def publish(reports, manifest, revision, provenance):
    root = Path.cwd()
    candidates = {}
    for entry in manifest["include"]:
        platform, component, tag = entry["platform"], entry["component"], entry["tag"]
        if platform not in CASES or tag != (f"{platform}-{component}" if component else platform):
            raise SystemExit("Invalid animation publication scope")
        folder = latest_motion_report(reports, f"{tag}-motion-report-first")
        for case, phases in selection(platform, component).items():
            for phase in phases:
                rel = Path(case) / f"{phase}.png"
                candidate = folder / rel
                with Image.open(candidate) as frame:
                    if frame.format != "PNG":
                        raise ValueError(f"Invalid animation frame {candidate}")
                    frame.verify()
                candidates[Path("animations") / platform / rel] = candidate
    paths = [str(path) for path in candidates]
    if not paths or subprocess.run(["git", "diff", "--quiet", revision, "HEAD", "--", *paths]).returncode:
        raise SystemExit("Selected animation baselines changed during review or the selection was empty")
    for dest, source in candidates.items():
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, dest)
    for folder in {path.parent for path in candidates}:
        (folder / "Index.md").unlink(missing_ok=True)
    paths += [str(path.relative_to(root)) for path in index(root, provenance)]
    subprocess.run(["git", "add", "--", *paths], check=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("plan", "compare", "index", "publish", "motion-report"))
    parser.add_argument("--platform", choices=tuple(CASES))
    parser.add_argument("--component", default="")
    parser.add_argument("--artifact")
    for argument in ("reference", "candidate", "output", "reports"):
        parser.add_argument(f"--{argument}", type=Path)
    args = parser.parse_args()
    if args.mode == "plan":
        plan()
    elif args.mode == "compare":
        raise SystemExit(compare(args.platform, args.component, args.reference, args.candidate, args.output))
    elif args.mode == "publish":
        publish(args.reports, json.loads(os.environ["CASES"]), os.environ["REVISION"], os.environ["PROVENANCE"])
    elif args.mode == "motion-report":
        if args.reports is None or not args.artifact:
            parser.error("motion-report requires --reports and --artifact")
        print(latest_motion_report(args.reports, args.artifact))
    else:
        index(args.output.resolve())
