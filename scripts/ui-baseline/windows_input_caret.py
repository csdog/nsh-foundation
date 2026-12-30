"""Validate the two original Windows Basic Input focus bursts against the neutral field."""

from shutil import copyfile

from PIL import Image, ImageChops


# The native text host can blink independently of SetCaretBlinkTime.
SAMPLE_DELAYS_MS = (0, 143, 179, 211, 239)


def empty_caret(frame, focused, bounds, theme):
    """Return the visible caret box only if it is the sole change in the client."""
    box = ImageChops.difference(frame, focused).getbbox()
    if box is None:
        return None
    x, y, _, height = bounds
    left, top, right, bottom = box
    if (not x + 8 <= left <= x + 13 or right != left + 1
            or not y + 3 <= top < bottom <= y + height - 3 or bottom - top < height // 2):
        raise ValueError("Windows Input changed outside the empty insertion caret")
    color = frame.getpixel((left, top))
    background = focused.getpixel((left, top))
    contrast = background[0] - color[0] if theme == "light" else color[0] - background[0]
    if (contrast < 24 or not color[0] == color[1] == color[2]
            or frame.crop(box).getcolors(1) != [(bottom - top, color)]
            or focused.crop(box).getcolors(1) != [(bottom - top, background)]):
        raise ValueError("Invalid Windows Input caret paint")
    return box


def select_focus_samples(raw, held, neutral, bounds, theme, paths):
    """Keep the earliest caret-off original in each burst. Never consult a baseline."""
    x, y, width, height = bounds
    interior = (x + 8, y + 6, x + width - 8, y + height - 6)
    with Image.open(neutral) as image:
        reference = image.crop(interior).convert("RGB")
    chosen = {}
    # A blink may hide the caret, but its bounds and paint must stay fixed across both bursts.
    visible_caret = None
    for phase, target in (("focus", raw), ("held", held)):
        samples = []
        for index in range(len(SAMPLE_DELAYS_MS)):
            path = raw.with_name(f"{raw.stem}-{phase}-{index}.png")
            paths[f"{raw.parent.name}-{phase}-{index}"] = path
            with Image.open(path) as image:
                if image.format != "PNG" or image.size != (384, 480):
                    raise ValueError("Expected a full Windows Input client PNG")
                samples.append((path, image.convert("RGBA")))
        for path, sample in samples:
            if not ImageChops.difference(reference, sample.crop(interior).convert("RGB")).getbbox():
                for source, other in samples:
                    if ImageChops.difference(other.getchannel("A"), sample.getchannel("A")).getbbox():
                        raise ValueError("Windows Input sample opacity changed")
                    box = empty_caret(other.convert("RGB"), sample.convert("RGB"), bounds, theme)
                    if box is not None:
                        caret = (box, other.getpixel(box[:2]))
                        if visible_caret is not None and caret != visible_caret:
                            raise ValueError(f"Windows Input caret bounds or color changed in {source.name}")
                        visible_caret = caret
                copyfile(path, target)
                chosen[f"{phase}_original"] = path.name
                break
        else:
            raise ValueError(f"No caret-off Windows Input original during {phase}")
    return chosen
