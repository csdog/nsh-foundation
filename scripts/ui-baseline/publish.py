"""Plan a component review and stage its validated screenshot updates."""

import argparse
from fnmatch import fnmatchcase
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

from baseline_layout import BASELINE_REMOTE, static_baseline_paths

PLATFORMS = ("web", "linux", "windows", "android", "ios")
WEB_INTERACTION_FIXTURES = ("web-form-interactions", "web-form-select-recheck", "web-overlay-interactions")
PNG_NAME = re.compile(r"[a-z0-9][a-z0-9-]*\.png")


LABEL = re.compile(r"publish:(?:(web|linux|windows|android|ios):)?([a-z0-9]+(?:-[a-z0-9]+)*)")
SLUG = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
SHA = re.compile(r"[a-f0-9]{40}")


def resolve_static_dispatch(matrix, selection, runner):
    """Reject bad selectors before provisioning a capture runner."""
    selectors = [selector.strip() for selector in selection.split(",")]
    if not all(selectors):
        raise SystemExit("The static case list contains an empty selector")
    unmatched = set(selectors)
    selected = []
    for row in matrix:
        cases = json.loads(subprocess.check_output([
            sys.executable, runner, "list", "--platform", row["platform"], "--case", "*",
        ]))
        supported = [selector for selector in selectors
                     if any(fnmatchcase(case["name"], selector) for case in cases)]
        managed_slider = "slider-touch-dragged"
        if row["platform"] == "android" and row["mode"] == "verify" and any(
            fnmatchcase(managed_slider, selector) for selector in supported
        ):
            if (os.environ["CASE"] != managed_slider or row["device"] != "emulator-5554"
                    or not SHA.fullmatch(os.environ["BASELINE_REVISION"])
                    or os.environ["GITHUB_REF"] not in (
                        "refs/heads/main", "refs/heads/baseline-android-slider-managed-verify",
                    )):
                raise SystemExit("Verify Android Slider drag through its exact managed workflow dispatch")
        if supported:
            unmatched.difference_update(supported)
            selected.append({**row, "case": ",".join(supported)})
    if unmatched:
        raise SystemExit("No planned static cases match " + ", ".join(sorted(unmatched)))
    return selected


def merged_labels(pulls, source):
    return [label["name"] for pr in pulls
            if pr["merged_at"] and pr["base"]["ref"] == "main" and pr["merge_commit_sha"] == source
            for label in pr["labels"] if LABEL.fullmatch(label["name"])]


WEB_BATCH = "all-components"


def web_manifest(runner):
    cases = json.loads(subprocess.check_output([sys.executable, runner, "list", "--platform", "web"]))
    owners = {}
    for case in cases:
        for profile in case["profiles"]:
            for theme in case["themes"]:
                name = f"{case['name']}-{profile}-{theme}.png"
                if name in owners or not SLUG.fullmatch(case["component"]):
                    raise SystemExit(f"Invalid Web publication entry: {name}")
                owners[name] = case["component"]
    return owners


def plan():
    mode, source = os.environ["MODE"], os.environ["SOURCE_SHA"]
    platform, component = os.environ["PLATFORM"], os.environ["COMPONENT"]
    requested, matrix, expected = {}, [], {}
    if os.environ.get("CASE", "").strip() in WEB_INTERACTION_FIXTURES and mode != "visual-fixture":
        raise SystemExit("Web interaction fixtures require visual-fixture mode")
    if mode == "publish" and os.environ["GITHUB_REF"] != "refs/heads/main":
        raise SystemExit("Publication requires an approved source commit on main")
    labels = []
    if os.environ["GITHUB_EVENT_NAME"] == "push" and os.environ["GITHUB_REF"] == "refs/heads/main":
        labels = merged_labels(json.loads(Path(os.environ["MERGED_PULLS"]).read_text()), source)
    if labels:
        mode = "publish"
        for label in labels:
            scope, name = LABEL.fullmatch(label).groups()
            requested.setdefault(name, set()).update((scope,) if scope else PLATFORMS)
    elif mode in ("publish", "component-review"):
        if not SLUG.fullmatch(component):
            raise SystemExit("An exact component slug is required")
        requested[component] = set(PLATFORMS if platform == "all" else (platform,))
    elif mode == "page-review":
        if (os.environ["GITHUB_EVENT_NAME"] != "workflow_dispatch" or platform != "web"
                or component or os.environ["CASE"] or os.environ["DEVICE"]
                or not SHA.fullmatch(os.environ.get("PAGE_REFERENCE_REVISION", ""))):
            raise SystemExit("Page review requires the Web platform and a full shadcn reference SHA")
        matrix.append(dict(platform="web", mode=mode, case="", component="", device="", suffix="-pages"))
    elif mode == "visual-fixture":
        case = os.environ["CASE"].strip()
        fixtures = json.loads(Path(__file__).with_name("visual-fixtures.json").read_text(encoding="utf-8"))
        platforms_by_fixture = dict.fromkeys(fixtures, PLATFORMS)
        # Keep separate capture routes out of the archived Dropdown fixture digest.
        platforms_by_fixture["button-default-held"] = ("linux", "ios")
        platforms_by_fixture["button-default-held-windows-clean"] = ("windows",)
        platforms_by_fixture["button-default-held-android-clean"] = ("android",)
        platforms_by_fixture["dropdown-menu-default-motion"] = ("web",)
        platforms_by_fixture.update(dict.fromkeys(WEB_INTERACTION_FIXTURES, ("web",)))
        if case not in platforms_by_fixture or component:
            raise SystemExit("Select one exact visual fixture case")
        if case == "dropdown-menu-default-motion" and platform != "web":
            raise SystemExit("Dropdown Menu motion requires the Web visual fixture platform")
        if case in WEB_INTERACTION_FIXTURES and platform != "web":
            raise SystemExit("Web interaction fixtures require the Web visual fixture platform")
        device = os.environ["DEVICE"]
        supported = platforms_by_fixture[case]
        if platform not in (*supported, "all") or (device and platform not in ("android", "ios")):
            raise SystemExit("Choose a visual fixture platform. A device applies only to Android or iOS.")
        if case == "button-default-held-android-clean" and device not in ("", "emulator-5554"):
            raise SystemExit("Clean Android Button capture requires the managed emulator-5554")
        for target in supported if platform == "all" else (platform,):
            matrix.append(dict(platform=target, mode=mode, case=case, component="",
                               device=device or ("iPhone 16 Pro Max" if target == "ios" else ""),
                               suffix=f"-{case}"))
    else:
        selected_cases = os.environ["CASE"].strip()
        device = os.environ["DEVICE"]
        if platform == "all" and mode == "review" and selected_cases and not device:
            for target in PLATFORMS:
                matrix.append(dict(platform=target, mode=mode, case=selected_cases,
                                   component="", device="", suffix=""))
        elif platform in PLATFORMS:
            matrix.append(dict(platform=platform, mode=mode, case=selected_cases,
                               component="", device=device, suffix=""))
        else:
            raise SystemExit("Select one platform for this mode")

    runner = Path(__file__).with_name("run.py")
    if os.environ["GITHUB_EVENT_NAME"] == "workflow_dispatch" and mode in ("verify", "review", "capture") and selected_cases:
        matrix = resolve_static_dispatch(matrix, selected_cases, runner)
    if WEB_BATCH in requested:
        if requested != {WEB_BATCH: {"web"}} or os.environ["DEVICE"]:
            raise SystemExit("Use publish:web:all-components alone")
        expected[f"web-ui-report-{WEB_BATCH}"] = dict(
            platform="web", component=WEB_BATCH, names=sorted(web_manifest(runner)))
        matrix.append(dict(platform="web", mode="review", case="*", component="",
                           suffix=f"-{WEB_BATCH}", device=""))
        requested.clear()
    for name, platforms in sorted(requested.items()):
        found = False
        for target in sorted(platforms):
            result = subprocess.check_output([
                sys.executable, runner, "list", "--platform", target, "--component", name,
            ])
            names = sorted(
                f"{case['name']}-{profile}-{theme}.png"
                for case in json.loads(result)
                for profile in case["profiles"]
                for theme in case["themes"]
            )
            if names:
                found = True
                suffix = f"-{name}"
                expected[f"{target}-ui-report{suffix}"] = dict(platform=target, component=name, names=names)
                device = os.environ["DEVICE"] if platform == target else ""
                matrix.append(dict(platform=target, mode="review", case="", component=name, suffix=suffix,
                                   device=device or ("iPhone 16 Pro Max" if target == "ios" else "")))
        if not found:
            raise SystemExit(f"No planned cases for {name} on {', '.join(sorted(platforms))}")

    revision = os.environ["BASELINE_REVISION"]
    if matrix and not revision:
        refs = subprocess.check_output(["git", "ls-remote", "--exit-code", BASELINE_REMOTE, "refs/heads/main"], text=True)
        revision = refs.split()[0]
    if matrix and not (SHA.fullmatch(source) and SHA.fullmatch(revision)):
        raise SystemExit("Full source and approved baseline commit SHAs are required")
    event = os.environ["GITHUB_EVENT_NAME"]
    if event in ("pull_request", "schedule"):
        from impact import automated_matrix

        if mode != "verify":
            raise SystemExit("Automated checks must be read-only")
        matrix = automated_matrix(PLATFORMS, os.environ["APPROVED_TREE"], revision,
                                  os.environ.get("PR_BASE"), source, event == "schedule")
    with open(os.environ["GITHUB_OUTPUT"], "a") as output:
        print(f"matrix={json.dumps({'include': matrix})}", file=output)
        print(f"count={len(matrix)}", file=output)
        print(f"expected={json.dumps(expected)}", file=output)
        print(f"revision={revision}", file=output)
        print(f"source={source}", file=output)
        print(f"mode={mode}", file=output)


def publish():
    from PIL import Image, ImageChops

    root = Path(os.environ["REPORTS"])
    expected = json.loads(os.environ["EXPECTED"])
    revision = os.environ["REVISION"]
    source = os.environ["SOURCE_SHA"]
    if not expected:
        raise SystemExit("No publication manifests")
    candidates = {}
    checked_paths = set()
    platforms = set()
    for artifact, scope in expected.items():
        platform, component, names = scope["platform"], scope["component"], scope["names"]
        if platform not in PLATFORMS or not SLUG.fullmatch(component) or artifact != f"{platform}-ui-report-{component}":
            raise SystemExit("Invalid publication scope")
        platforms.add(platform)
        if not names or len(names) != len(set(names)) or not all(PNG_NAME.fullmatch(name) for name in names):
            raise SystemExit(f"Invalid screenshot paths for {platform}")
        folder = root / artifact
        report = json.loads((folder / "result.json").read_text())
        run = report["run"]
        if (run["platform"], run["mode"], run["checkout"], run["baseline"]) != (platform, "review", source, revision):
            raise SystemExit(f"Review provenance mismatch for {platform}")
        owners = (web_manifest(Path(__file__).with_name("run.py"))
                  if platform == "web" and component == WEB_BATCH else dict.fromkeys(names, component))
        if sorted(owners) != sorted(names):
            raise SystemExit("Publication manifest differs from the source plan")
        approved = sorted(f"{row['name']}.png" for row in report["cases"] if row["status"] == "review"
                          and row["case"].split("/", 1)[0] == owners.get(f"{row['name']}.png"))
        if report["issues"] or len(report["cases"]) != len(names) or approved != sorted(names):
            raise SystemExit(f"Incomplete candidate review for {platform}")
        for name in names:
            candidate = folder / "candidate" / name
            if candidate.read_bytes() != (folder / "actual" / name).read_bytes():
                raise SystemExit(f"Candidate differs from first capture: {platform}/{name}")
            with Image.open(candidate) as first, Image.open(folder / "repeat" / name) as second:
                if (first.format != "PNG" or second.format != "PNG" or first.size != second.size
                        or ImageChops.difference(first.convert("RGB"), second.convert("RGB")).getbbox()):
                    raise SystemExit(f"Candidate failed repeatability: {platform}/{name}")
            destination, legacy = map(Path, static_baseline_paths(platform, owners[name], name))
            if legacy.is_file():
                raise SystemExit(f"Migrate the existing static baseline before publishing: {legacy} → {destination}")
            if destination in candidates:
                raise SystemExit(f"Duplicate screenshot update: {destination}")
            candidates[destination] = candidate
            checked_paths.update((destination, legacy))
    if subprocess.run(["git", "diff", "--quiet", revision, "HEAD", "--",
                       *sorted(map(str, checked_paths))]).returncode:
        raise SystemExit("Selected baselines changed during review. Review the current revision again.")
    for destination, candidate in candidates.items():
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(candidate, destination)
    paths = list(map(str, candidates))
    from index import generate

    paths.extend(str(path.relative_to(Path.cwd())) for path in generate(Path.cwd(), sorted(platforms)))
    subprocess.run(["git", "add", "--", *paths], check=True)


def verify_plan():
    """Derive one verification batch per platform from an approved static baseline diff."""
    from run import ANDROID_SLIDER_DRAG, ANDROID_TRACE_OPEN, git, require_approved_android_trace, revision

    parser = argparse.ArgumentParser(prog="publish.py verify-plan")
    parser.add_argument("baselines", type=Path)
    parser.add_argument("previous")
    parser.add_argument("approved")
    args = parser.parse_args(sys.argv[2:])
    if not all(SHA.fullmatch(value) for value in (args.previous, args.approved)):
        parser.error("Previous and approved baseline revisions must be full commit SHAs")
    previous = revision(args.baselines, args.previous)
    approved = revision(args.baselines, args.approved)
    git(args.baselines, "merge-base", "--is-ancestor", previous, approved)
    diff = git(args.baselines, "diff", "--name-status", "--no-renames", "--diff-filter=AMDT", "-z",
               previous, approved, "--", *PLATFORMS).split("\0")
    changed = dict(zip(diff[1::2], diff[::2]))
    runner = Path(__file__).with_name("run.py")
    batches = []
    for platform in PLATFORMS:
        pictures = {name for name in changed if name.startswith(f"{platform}/") and name.endswith(".png")}
        if not pictures:
            continue
        cases = json.loads(subprocess.check_output([
            sys.executable, runner, "list", "--platform", platform, "--case", "*",
        ]))
        selected = {}
        removed_legacy = set()
        legacy_aliases = set()
        for case in cases:
            layouts = [
                static_baseline_paths(platform, case["component"], f"{case['name']}-{profile}-{theme}.png")
                for profile in case["profiles"] for theme in case["themes"]
            ]
            paths = {str(grouped) for grouped, _ in layouts}
            aliases = {str(legacy) for _, legacy in layouts}
            old_paths = {alias for alias in aliases if changed.get(alias) == "D"}
            if paths & pictures or old_paths:
                selected[case["name"]] = paths
                removed_legacy.update(old_paths)
                legacy_aliases.update(aliases)

        verifying = set().union(*selected.values())
        unknown = pictures - verifying - removed_legacy
        if unknown:
            parser.error("Unplanned or ungrouped static PNGs: " + ", ".join(sorted(unknown)))
        stored = {}
        for entry in git(args.baselines, "ls-tree", "-rz", approved, "--", platform).split("\0"):
            if entry:
                info, path = entry.split("\t", 1)
                stored[path] = info
        duplicates = legacy_aliases & stored.keys()
        if duplicates:
            parser.error("Legacy paths still duplicate grouped static PNGs: " + ", ".join(sorted(duplicates)))
        missing = {path for path in verifying
                   if not stored.get(path, "").startswith(("100644 blob ", "100755 blob "))}
        if missing:
            parser.error("Missing approved profiles or themes: " + ", ".join(sorted(missing)))

        if platform == "android" and ANDROID_TRACE_OPEN in selected:
            try:
                require_approved_android_trace(args.baselines, approved)
            except (OSError, ValueError, subprocess.SubprocessError) as error:
                parser.error(str(error))
        ordinary = sorted(selected)
        device = "emulator-5554" if platform == "android" and ANDROID_TRACE_OPEN in selected else ""
        scopes = [(ordinary, device)]
        if platform == "android" and ANDROID_SLIDER_DRAG in selected:
            ordinary.remove(ANDROID_SLIDER_DRAG)
            scopes.append(([ANDROID_SLIDER_DRAG], "emulator-5554"))
        for names, device in scopes:
            if names:
                paths = set().union(*(selected[name] for name in names))
                batches.append({
                    "platform": platform, "case": ",".join(names), "device": device,
                    "changed_images": len(paths & pictures), "verify_images": len(paths),
                })
    print(json.dumps({"baseline": approved, "batches": batches}, indent=2))


if __name__ == "__main__":
    {"plan": plan, "publish": publish, "verify-plan": verify_plan}[sys.argv[1]]()
