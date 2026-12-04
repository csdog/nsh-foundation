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


def decode(original):
    """Validate the pinned encoder's complete, full-size PNG before decoding RGB."""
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
                return image.convert("RGB").tobytes()
    raise ValueError("Missing inline PNG end")


class PngObservation:
    def __init__(self):
        self.received_wall_ms = []
        self.decoded_ns = []

    def receive(self, session, sample):
        index = len(self.received_wall_ms)
        self.received_wall_ms.append(time.time_ns() // 1_000_000)
        self.decoded_ns.append(None)
        if index == 0:
            session.coordinate(self.observe, session, index, sample)

    def observe(self, session, index, sample):
        sequence, stamp, received, original = sample
        try:
            pixels = decode(original)
        except OSError:
            raise ValueError("Inline PNG decoder rejected original") from None
        self.decoded_ns[index] = time.monotonic_ns()
        session.frame(sequence, stamp, received, pixels, received_wall_ms=self.received_wall_ms[index])

    def finish(self, session, images):
        for index, sample in enumerate(images[1:], 1):
            session.coordinate(self.observe, session, index, sample)
