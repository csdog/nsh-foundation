"""Paths for static screenshots in the published baseline repository."""

from pathlib import PurePosixPath


BASELINE_REMOTE = "https://github.com/csdog/nsh-foundation-baselines.git"


def static_baseline_paths(platform, component, filename):
    platform_path = PurePosixPath(platform)
    return platform_path / component / filename, platform_path / filename
