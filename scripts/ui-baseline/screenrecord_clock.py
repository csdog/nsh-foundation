"""Match Android screenrecord's Winscope v2 clock to original video frames."""

from fractions import Fraction
import json
import mmap
import struct
import subprocess


MAGIC = b"#VV1NSC0PET1ME2#"
HEADER = struct.Struct("<IqI")
NANOSECONDS = 1_000_000_000


def media_data(data):
    """Yield the payload bounds of each top-level MP4 media data box."""
    offset = 0
    while offset < len(data):
        if offset + 8 > len(data):
            raise ValueError("Truncated MP4 box header")
        size, kind = struct.unpack_from(">I4s", data, offset)
        header = 8
        if size == 1:
            header = 16
            if offset + header > len(data):
                raise ValueError("Truncated extended MP4 box header")
            size, = struct.unpack_from(">Q", data, offset + 8)
        elif size == 0:
            size = len(data) - offset
        if size < header or offset + size > len(data):
            raise ValueError("Invalid MP4 box size")
        if kind == b"mdat":
            yield offset + header, offset + size
        offset += size


def winscope_clock(data, frame_count):
    """Read one complete Winscope v2 packet from MP4 media data."""
    clocks = []
    for begin, end in media_data(data):
        marker = data.find(MAGIC, begin, end)
        while marker != -1:
            header = marker + len(MAGIC)
            start = header + HEADER.size
            if start <= end:
                version, _, count = HEADER.unpack_from(data, header)
                if version == 2 and count == frame_count and start + count * 8 <= end:
                    clocks.append(struct.unpack_from(f"<{count}Q", data, start))
            marker = data.find(MAGIC, header, end)
    if len(clocks) != 1:
        raise ValueError("Missing or ambiguous Winscope v2 frame timestamps")
    return clocks[0]


def read_frame_clock(video):
    """Return the MP4 time base and paired video PTS and guest boot-clock nanoseconds."""
    probe = json.loads(subprocess.check_output([
        "ffprobe", "-v", "error", "-select_streams", "v:0",
        "-show_entries", "stream=time_base:frame=pts", "-of", "json", str(video),
    ], timeout=15))
    streams = probe.get("streams", [])
    if len(streams) != 1:
        raise ValueError("Expected one video timeline")
    time_base = Fraction(streams[0]["time_base"])
    pts = [int(frame["pts"]) for frame in probe.get("frames", [])]
    if time_base <= 0 or len(pts) < 2 or any(a >= b for a, b in zip(pts, pts[1:])):
        raise ValueError("Video frame PTS are missing or non-increasing")
    with video.open("rb") as file, mmap.mmap(file.fileno(), 0, access=mmap.ACCESS_READ) as data:
        boot = winscope_clock(data, len(pts))
    if boot[0] <= 0 or any(a >= b for a, b in zip(boot, boot[1:])):
        raise ValueError("Winscope boot-clock times are missing or non-increasing")
    tick = time_base * NANOSECONDS
    # MP4 may round the first and later samples differently. Allow one MP4 tick
    # plus one microsecond for screenrecord's encoder timestamps.
    if any(abs((guest - boot[0]) - (video_pts - pts[0]) * tick) > tick + 1000
           for video_pts, guest in zip(pts, boot)):
        raise ValueError("Winscope boot-clock times do not match video PTS")
    return time_base, list(zip(pts, boot))
