"""Decode a calibration tag from an original 1080×2400 host RGB response.

A decoded tag is an observation, never a presentation receipt. No pixels
are written and no time from an Emulator response is treated as guest PTS.
"""
import argparse
from binascii import crc_hqx
from hashlib import sha256
import json
from pathlib import Path
import re
from struct import Struct


WIDTH, HEIGHT = 1080, 2400
COLUMNS, ROWS = 16, 11
MAGIC = 0xCA71
PAYLOAD = Struct(">HQQHH")


def parse_nonce(text):
    if re.fullmatch(r"[0-9a-f]{16}", text) and text != "0000000000000000":
        return int(text, 16)
    raise ValueError("Expected a nonzero 16-digit lowercase hexadecimal nonce")


def decode_tag(data, nonce):
    if len(data) != PAYLOAD.size:
        raise ValueError("Incomplete calibration tag")
    magic, encoded_nonce, vsync_id, serial, checksum = PAYLOAD.unpack(data)
    if magic != MAGIC or checksum != crc_hqx(data[:-2], 0xFFFF):
        raise ValueError("Calibration magic or checksum mismatch")
    if not nonce or nonce != encoded_nonce or not 0 < vsync_id <= (1 << 63) - 1 or serial == 0:
        raise ValueError("Invalid nonce, preferred VSync ID, or draw serial")
    return {"nonce": f"{nonce:016x}", "preferred_vsync_id": vsync_id, "draw_serial": serial}


def observe(original, nonce, left, top, density):
    if len(original) != WIDTH * HEIGHT * 3:
        raise ValueError("Expected one complete original RGB888 response")
    if not 1 <= density <= 6:
        raise ValueError("Invalid native pixel density")
    tag_bottom = top + (20 + ROWS * 4) * density
    tag_right = left + 88 * density
    if left < 0 or top < 0 or tag_right > WIDTH or tag_bottom > HEIGHT:
        raise ValueError("Calibration marker lies outside the original")
    def bit_at(canvas_x, canvas_y):
        x = int(left + canvas_x * density)
        y = int(top + canvas_y * density)
        # Work in the original raw buffer. Sample well inside each cell.
        channels = [
            original[3 * ((y + dy) * WIDTH + x + dx) + channel]
            for dy in (-1, 0, 1)
            for dx in (-1, 0, 1)
            for channel in range(3)
        ]
        if max(channels) <= 48:
            return 0
        if min(channels) >= 207:
            return 1
        raise ValueError("Unreadable calibration pixel")

    cells = [bit_at(index * 8 + 4, 10) for index in range(11)]
    if cells[0] or not cells[-1] or sum(cells[1:10]) % 2:
        raise ValueError("Control ordinal guards or parity mismatch")
    ordinal = sum(bit << (7 - index) for index, bit in enumerate(cells[1:9]))

    encoded = bytearray(PAYLOAD.size)
    for row in range(ROWS):
        for col in range(COLUMNS):
            bit = row * COLUMNS + col
            if bit_at(col * 4 + 2, 22 + row * 4):
                encoded[bit // 8] |= 0x80 >> (bit % 8)

    return {
        "kind": "tagged-canvas-observation",
        "raw_sha256": sha256(original).hexdigest(),
        "control_ordinal": ordinal,
        **decode_tag(encoded, nonce),
        "physical_presentation_verified": False,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rgb", type=Path)
    parser.add_argument("--nonce", required=True)
    parser.add_argument("--canvas-left", type=int, required=True)
    parser.add_argument("--canvas-top", type=int, required=True)
    parser.add_argument("--density", type=float, required=True)
    args = parser.parse_args()
    try:
        nonce = parse_nonce(args.nonce)
        observed = observe(args.rgb.read_bytes(), nonce, args.canvas_left, args.canvas_top, args.density)
    except (OSError, ValueError) as error:
        parser.exit(1, f"{error}\n")
    print(json.dumps(observed))
