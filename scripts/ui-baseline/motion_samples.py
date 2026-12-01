"""Pixel measurements for captured component motion."""


def thumb_center(track, inset=2):
    """Horizontal center of the light Switch thumb on the track's center row."""
    row = track.height // 2
    bright = [x for x in range(inset, track.width - inset)
              if track.getpixel((x, row)) >= 245]
    return sum(bright) / len(bright) if bright else None
