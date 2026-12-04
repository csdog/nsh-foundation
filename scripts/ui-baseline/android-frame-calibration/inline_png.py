"""Immutable PNG originals for the isolated stock-controller experiment."""
from io import BytesIO
import struct
import time
import zlib

from PIL import Image

from rendezvous import FRAME_BYTES, HEIGHT, WIDTH

PNG_MAX_BYTES = FRAME_BYTES + 65536
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


def request(image_format):
    original = image_format(format=image_format.PNG, display=0)
    if original.format != 0 or original.display != 0 or original.HasField("transport") or original.SerializeToString() != b"":
        raise ValueError("Unexpected trusted inline PNG request")
    return original


def decode(original, *, swatch_xy):
    """Return exact decoded RGB and row orders with an opaque 3×3 witness."""
    x, y = swatch_xy
    if not 1 <= x <= WIDTH - 2 or not 1 <= y <= HEIGHT - 2:
        raise ValueError("PNG witness is outside the complete display")
    if not 45 <= len(original) <= PNG_MAX_BYTES or not original.startswith(PNG_SIGNATURE):
        raise ValueError("Invalid inline PNG container size or signature")
    offset = len(PNG_SIGNATURE)
    order = b"IHDR"
    compressed = []
    while offset + 12 <= len(original):
        size, chunk = struct.unpack_from(">I4s", original, offset)
        start, end = offset + 8, offset + 8 + size
        if end + 4 > len(original) or chunk != order:
            raise ValueError("Unexpected inline PNG chunk or length")
        data = memoryview(original)[start:end]
        if struct.unpack_from(">I", original, end)[0] != zlib.crc32(data, zlib.crc32(chunk)):
            raise ValueError("Invalid inline PNG chunk checksum")
        offset = end + 4
        if chunk == b"IHDR":
            if size != 13:
                raise ValueError("Invalid inline PNG header length")
            width, height, depth, color, compression, filtering, interlace = struct.unpack(">IIBBBBB", data)
            if ((width, height, depth, compression, filtering, interlace) != (WIDTH, HEIGHT, 8, 0, 0, 0)
                    or color not in (2, 6)):
                raise ValueError("Expected native-size, noninterlaced 8-bit inline RGB or RGBA PNG")
            expected = HEIGHT * (1 + WIDTH * (3 if color == 2 else 4))
            order = b"IDAT"
        elif chunk == b"IDAT":
            compressed.append(data)
            if original[offset + 4:offset + 8] == b"IEND":
                order = b"IEND"
        else:
            if size != 0 or offset != len(original):
                raise ValueError("Trailing bytes or invalid inline PNG end")
            decompressor = zlib.decompressobj()
            try:
                rows = decompressor.decompress(b"".join(compressed), expected + 1)
            except zlib.error:
                raise ValueError("Invalid inline PNG compressed stream") from None
            if (len(rows) != expected or not decompressor.eof or decompressor.unused_data
                    or decompressor.unconsumed_tail):
                raise ValueError("Incomplete inline PNG compressed stream")
            with Image.open(BytesIO(original), formats=("PNG",)) as image:
                if image.size != (WIDTH, HEIGHT) or image.mode != ("RGB" if color == 2 else "RGBA"):
                    raise ValueError("Inline PNG decoder does not match the original header")
                image.load()
                if image.mode == "RGB":
                    opaque_rows = (False, True)
                else:
                    pixels = image.load()
                    opaque_rows = tuple(
                        bottom_up for bottom_up, row in ((False, y), (True, HEIGHT - y - 1))
                        if all(pixels[x + dx, row + dy][3] == 255 for dx in (-1, 0, 1) for dy in (-1, 0, 1))
                    )
                return image.convert("RGB").tobytes(), opaque_rows
    raise ValueError("Missing inline PNG end")


class PngObservation:
    def __init__(self):
        self.received_wall_ms = []
        self.decoded_ns = []
        self.stream_drained_ns = None

    def receive(self, session, sample):
        index = len(self.received_wall_ms)
        self.received_wall_ms.append(time.time_ns() // 1_000_000)
        self.decoded_ns.append(None)
        if index == 0:
            session.coordinate(self.observe, session, index, sample)

    def observe(self, session, index, sample):
        sequence, stamp, received, original = sample
        try:
            pixels, opaque_rows = decode(original, swatch_xy=(session.x, session.y))
        except OSError:
            raise ValueError("Inline PNG decoder rejected original") from None
        self.decoded_ns[index] = time.monotonic_ns()
        session.frame(sequence, stamp, received, pixels, received_wall_ms=self.received_wall_ms[index],
                      opaque_rows=opaque_rows)

    def finish(self, session, images):
        self.stream_drained_ns = time.monotonic_ns()
        for index, sample in enumerate(images[1:], 1):
            session.coordinate(self.observe, session, index, sample)



def verify_clocks(samples, rendezvous, drain):
    """Binding of raw PNG receive/decode clocks to the acknowledged real-input observation."""
    handoff = rendezvous["publication"]
    started = handoff["stream_started_monotonic_ns"]
    first = handoff["first_received_monotonic_ns"]
    published = handoff["published_monotonic_ns"]
    wall_start = handoff["stream_started_wall_ms"]
    if type(drain) is not int:
        raise ValueError("Missing PNG stream drain clock")
    previous_receive = started - 1
    previous_stamp = wall_start * 1000 - 1
    previous_decode = first
    for index, sample in enumerate(samples):
        receive = sample["host_received_monotonic_ns"]
        stamp = sample["host_before_copy_unix_us"]
        wall = sample["host_received_wall_ms"]
        decoded = sample["host_png_decoded_monotonic_ns"]
        if (any(type(clock) is not int for clock in (receive, stamp, wall, decoded))
                or not (previous_receive < receive < drain and previous_stamp < stamp <= (wall + 1) * 1000
                        and decoded >= max(receive, previous_decode))):
            raise ValueError("PNG receive, pre-copy or decode clocks disagree")
        if index == 0:
            if not (receive == first <= decoded <= published < drain and wall == handoff["first_received_wall_ms"]):
                raise ValueError("PNG first decode was not complete before the native acknowledgement")
        elif decoded < drain:
            raise ValueError("A later PNG decoded before the stream drained")
        previous_receive = receive
        previous_stamp = stamp
        previous_decode = decoded
    yellow_index = rendezvous["first_yellow_index"]
    yellow = samples[yellow_index]
    if not any(
        later["host_received_monotonic_ns"] - yellow["host_received_monotonic_ns"]
        == rendezvous["observed_postmark_receive_ns"]
        and later["host_before_copy_unix_us"] - yellow["host_before_copy_unix_us"] == rendezvous["observed_postmark_us"]
        for later in samples[yellow_index + 1:]
    ):
        raise ValueError("Reported PNG postmark does not match the original receive and pre-copy clocks")
