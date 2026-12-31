"""Plan read-only PR and daily checks against a single baseline tree."""

import json
from pathlib import Path
import re
import subprocess
import sys


def affected(paths, components):
    """None means full verification. Unknown shared code must not narrow coverage."""
    owners = set()
    for path in paths:
        if path.endswith(".md") or path.startswith("vendors/shadcn/"):
            continue
        match = re.match(r"crates/components/src/([^/.]+)(?:/|\.rs$)", path)
        if not match:
            match = re.match(r"apps/docs/src/examples/([^/]+)_examples/", path)
        if not match:
            return None
        owner = match[1].replace("_", "-")
        if owner not in components:
            return None
        owners.add(owner)
    return owners


def matrix_for(inventory, owners):
    # Fixtures and page captures have independent results and artifact names.
    jobs = []
    requested = owners if owners is not None else {case["component"] for case in inventory["web"]}
    for platform, cases in inventory.items():
        missing = requested - {case["component"] for case in cases}
        if missing:
            print(f"::warning::No static coverage on {platform} for {', '.join(sorted(missing))}")
        groups = {"fixtures": [], "pages": []}
        for case in cases:
            if owners is not None and case["component"] not in owners:
                continue
            groups[case["scope"]].append(case["name"])
        for group, names in groups.items():
            if names:
                jobs.append(dict(platform=platform, mode="verify", component="", device="",
                                 case=",".join(names), suffix="-" + group))
    return jobs


def automated_matrix(platforms, baseline, revision, base, source, daily):
    runner = Path(__file__).with_name("run.py")
    inventory = {}
    for platform in platforms:
        inventory[platform] = json.loads(subprocess.check_output([
            sys.executable, runner, "list", "--platform", platform,
            "--baselines", baseline, "--baseline-revision", revision,
        ]))
    owners = None
    if not daily:
        paths = subprocess.check_output([
            "git", "diff", "--name-only", "--no-renames", "-z", base, source, "--",
        ]).decode().strip("\0").split("\0")
        owners = affected(paths, {case["component"] for case in inventory["web"]})
    return matrix_for(inventory, owners)
