"""Paths for static screenshots in the published baseline repository."""

from pathlib import PurePosixPath


def static_baseline_paths(platform, component, filename):
    platform_path = PurePosixPath(platform)
    return platform_path / component / filename, platform_path / filename
