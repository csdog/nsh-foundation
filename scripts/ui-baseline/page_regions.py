"""Report site navigation separately without moving or omitting page pixels."""

from statistics import mean

from PIL import Image, ImageChops, ImageStat


# Only page captures contain site navigation. Standalone canvases and
# components retain the full comparison from their respective suites.
PAGES = (
    ("Create", "create-scrollbars", "create/scrollbars", "*/*/*.png", 48),
    ("Blocks", "blocks", "blocks", "gallery/*/*.png", 16),
    ("Charts", "charts-pages", "charts", "*/full-*.png", 28),
    ("Typeset", "typeset-pages", "typeset", "*/page/*.png", 20),
)


def region_scores(actual, expected):
    # Use the union of the two navigation bars at the pinned viewport sizes.
    # Compare the same rows on each side, so a body offset remains visible.
    split = {1440: 64, 390: 58}.get(expected.width)
    if actual.size != expected.size or split is None or expected.height <= split:
        raise ValueError(f"Unsupported page geometry: {actual.size} vs {expected.size}")
    diff = ImageChops.difference(actual.convert("RGB"), expected.convert("RGB"))
    for top, bottom in ((0, split), (split, diff.height)):
        region = diff.crop((0, top, diff.width, bottom))
        yield region.getbbox() is None, mean(ImageStat.Stat(region).mean)


def region_summary(root, reference):
    lines = [
        "| Page | Viewport | Header exact | Header RGB error | Body exact | Body RGB error |",
        "| --- | --- | ---: | ---: | ---: | ---: |",
    ]
    for title, output, source, pattern, count in PAGES:
        folder = reference / source
        files = sorted(folder.glob(pattern))
        if len(files) != count:
            raise ValueError(f"Expected {count} reference pages for {title}, found {len(files)}")
        groups = {1440: [], 390: []}
        for path in files:
            target = root / output / path.relative_to(folder)
            if not path.resolve().is_relative_to(reference.resolve()) or not target.resolve().is_relative_to(root.resolve()):
                raise ValueError(f"Page leaves its capture directory: {path.name}")
            with Image.open(target) as actual, Image.open(path) as expected:
                scores = tuple(region_scores(actual, expected))
                groups[expected.width].append(scores)
        for width, pages in groups.items():
            if len(pages) != count // 2:
                raise ValueError(f"Incomplete {title} captures at {width}px")
            cells = [title, f"{width}px"]
            for scores in zip(*pages):
                exact, errors = zip(*scores)
                cells.extend([f"{sum(exact)} / {len(pages)}", f"{mean(errors):.4f}"])
            lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines)
