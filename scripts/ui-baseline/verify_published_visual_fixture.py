"""Compare a fresh Dropdown Menu fixture run with an unpacked published archive."""

import argparse
import json
from pathlib import Path
import re

from verify_visual_fixture_repeat import (
    CASE, PLATFORMS, SIZE, THEMES, capture_run, compare, compare_metadata, digest, open_png,
    read_json, require, shadcn_run, validate_capture_geometry, validate_capture_report,
    validate_shadcn_provenance,
)


SHA = re.compile(r"[0-9a-f]{40}")
DIGEST = re.compile(r"[0-9a-f]{64}")
RUN_URL = "https://github.com/csdog/nsh-foundation/actions/runs/"
ARCHIVE_SCOPES = (*PLATFORMS, "shadcn")
INVALID_EVIDENCE = (KeyError, OSError, TypeError, ValueError)


def load_archive(directory):
    review = read_json(directory / "review.json")
    provenance = read_json(directory / "capture-provenance.json")
    source = review["source"]
    require(review["case"] == CASE and SHA.fullmatch(source) and review["mismatches"] == [],
            "Invalid or unsuccessful published review")
    runs = [review[side]["run"] for side in ("first", "second")]
    require(len(set(runs)) == 2 and all(type(run) is int and run > 0 for run in runs),
            "Published review needs two distinct run IDs")
    require(all(review[side]["url"] == RUN_URL + str(run) for side, run in zip(("first", "second"), runs))
            and set(provenance) == set(map(str, runs)), "Published source run links and provenance differ")
    rows = {(row["platform"], row["theme"]): row for row in review["images"]}
    require(set(rows) == {(scope, theme) for scope in ARCHIVE_SCOPES for theme in THEMES}
            and len(rows) == len(review["images"]), "Published review needs exactly one image per scope and theme")
    archive, review_metadata = {}, {"mismatches": [], "environment_variations": []}
    first, second = (provenance[str(run)] for run in runs)
    require(set(first) == set(second) == set(ARCHIVE_SCOPES), "Missing published capture provenance")
    reference_themes = set()
    for scope in ARCHIVE_SCOPES:
        images = {}
        if scope == "shadcn":
            archived, repeat = first[scope], second[scope]
            for reference, web in ((archived, first["web"]), (repeat, second["web"])):
                validate_shadcn_provenance(directory / "shadcn", reference, web)
        else:
            archived, repeat = (validate_capture_report(run[scope], scope, source) for run in (first, second))
        compare_metadata(scope, archived, repeat, review_metadata)
        for theme in THEMES:
            row = rows[scope, theme]
            path = directory / scope / f"{theme}.png"
            require(DIGEST.fullmatch(row["first_sha256"]) and DIGEST.fullmatch(row["second_sha256"])
                    and digest(path) == row["first_sha256"], f"{scope}/{theme}: invalid archived PNG digest")
            if scope == "shadcn":
                with open_png(path) as image:
                    require(image.size == SIZE, f"{scope}/{theme}: wrong canvas size")
                if row["pixels_equal"] is False:
                    require(row["first_sha256"] != row["second_sha256"],
                            f"{scope}/{theme}: variant PNGs have the same digest")
                    reference_themes.add(theme)
                else:
                    require(row["pixels_equal"] is True, f"{scope}/{theme}: missing pixel comparison")
            else:
                require(row["pixels_equal"] is True, f"{scope}/{theme}: unapproved NSH PNG")
                reported = next(capture for capture in archived["captures"] if capture["theme"] == theme)
                validate_capture_geometry(scope, reported, path)
            images[theme] = path
        archive[scope] = archived, images
    require(not review_metadata["mismatches"] and review_metadata["environment_variations"] == review["environment_variations"],
            "Archived environments disagree with their review")
    variations = review["reference_variations"]
    require({variation["theme"] for variation in variations} == reference_themes and len(variations) == len(reference_themes)
            and all(0 < variation["different_pixels"] <= SIZE[0] * SIZE[1] and 0 < variation["max_channel_delta"] <= 255
                    for variation in variations), "Archived reference variations disagree with their review")
    evidence = {key: review[key] for key in ("reference_variations", "environment_variations")}
    return source, runs, archive, evidence


def verify_published(directory, fresh_root, baseline_revision, source, run):
    report = {"case": CASE, "baseline": {"revision": baseline_revision, "path": str(directory)},
              "fresh": {"source": source, "run": run, "path": str(fresh_root)}, "images": [], "mismatches": [],
              "reference_variations": [], "environment_variations": []}
    try:
        archived_source, archived_runs, archive, archived_evidence = load_archive(directory)
        require(run not in archived_runs, "Use a fresh run distinct from both publication review captures")
    except INVALID_EVIDENCE as error:
        report["mismatches"].append(f"archive: {error}")
        return report
    report["baseline"].update(source=archived_source, runs=archived_runs, **archived_evidence)
    for platform in PLATFORMS:
        try:
            fresh_metadata, fresh_images = capture_run(fresh_root, platform, source)
            # Each source SHA was validated against its own capture on load.
            comparable_metadata = {**fresh_metadata, "source": archived_source}
            compare(platform, archive[platform], (comparable_metadata, fresh_images), report)
            if platform == "web":
                compare("shadcn", archive["shadcn"], shadcn_run(fresh_root, fresh_metadata), report)
        except INVALID_EVIDENCE as error:
            report["mismatches"].append(f"{platform}: {error}")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path, help="Unpacked fixtures/dropdown-menu/default-open directory")
    parser.add_argument("fresh", type=Path, help="Directory from gh run download")
    parser.add_argument("--baseline-revision", required=True, help="Full commit SHA of the unpacked baseline")
    parser.add_argument("--source", required=True, help="Full source SHA of the fresh capture")
    parser.add_argument("--run", required=True, type=int)
    args = parser.parse_args()
    if not SHA.fullmatch(args.baseline_revision) or not SHA.fullmatch(args.source) or args.run < 1:
        parser.error("Use full baseline/source SHAs and a positive fresh run ID")
    report = verify_published(args.archive.resolve(), args.fresh.resolve(), args.baseline_revision, args.source, args.run)
    print(json.dumps(report, separators=(",", ":")))
    return int(bool(report["mismatches"]))


if __name__ == "__main__":
    raise SystemExit(main())
