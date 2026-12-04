from binascii import crc_hqx
import unittest

from decode import HEIGHT, MAGIC, PAYLOAD, WIDTH, decode_tag, observe, parse_nonce


NONCE = 0xFB67BBDE4A096A3F
VSYNC = 1234567
SERIAL = 22
JAVA_VECTOR = "ca71fb67bbde4a096a3f000000000012d687001690f7"


def encoded(nonce=NONCE, vsync=VSYNC, serial=SERIAL):
    tag = PAYLOAD.pack(MAGIC, nonce, vsync, serial, 0)
    return tag[:-2] + crc_hqx(tag[:-2], 0xFFFF).to_bytes(2, "big")


class TagTest(unittest.TestCase):
    def test_round_trip(self):
        self.assertEqual(encoded().hex(), JAVA_VECTOR)
        self.assertEqual(decode_tag(encoded(), NONCE), {
            "nonce": f"{NONCE:016x}", "preferred_vsync_id": VSYNC, "draw_serial": SERIAL,
        })

    def test_canonical_nonce_including_leading_zero(self):
        text = "00000000000000ab"
        nonce = parse_nonce(text)
        self.assertEqual(decode_tag(encoded(nonce=nonce), nonce)["nonce"], text)
        for invalid in ("ab", "00000000000000AB", "0000000000000000", "0x"+text, text+"\n"):
            with self.subTest(nonce=invalid), self.assertRaises(ValueError):
                parse_nonce(invalid)

    def test_reject_missing_foreign_or_corrupt(self):
        for tag in (
            b"",
            encoded(nonce=0),
            encoded(nonce=0x1234),
            encoded(vsync=0),
            encoded(vsync=1 << 63),
            encoded(serial=0),
            encoded()[:-1] + b"\xff",
        ):
            with self.subTest(tag=tag), self.assertRaises(ValueError):
                decode_tag(tag, NONCE)

    def test_full_original_at_fractional_android_density(self):
        left, top, density = 12, 720, 2.625
        raw = bytearray(WIDTH * HEIGHT * 3)
        def set_color(canvas_x, canvas_y, color=b"\xff\xff\xff"):
            x = int(left + canvas_x * density)
            y = int(top + canvas_y * density)
            for v in (-1, 0, 1):
                for h in (-1, 0, 1):
                    p = 3 * ((y + v) * WIDTH + x + h)
                    raw[p:p + 3] = color

        payload = encoded()
        for bit in range(PAYLOAD.size * 8):
            row, col = divmod(bit, 16)
            if payload[bit // 8] & (0x80 >> (bit % 8)):
                set_color(col * 4 + 2, 22 + row * 4)
        ordinal = 21
        cells = [0, *((ordinal >> (7 - index)) & 1 for index in range(8)), ordinal.bit_count() % 2, 1]
        for index, bit in enumerate(cells):
            if bit:
                set_color(index * 8 + 4, 10)
        observed = observe(raw, NONCE, left, top, density)
        self.assertEqual(observed["preferred_vsync_id"], VSYNC)
        self.assertEqual(observed["control_ordinal"], ordinal)
        self.assertFalse(observed["physical_presentation_verified"])
        with self.assertRaises(ValueError):
            observe(raw[:-1], NONCE, left, top, density)
        with self.assertRaises(ValueError):
            observe(raw, NONCE, -1, top, density)
        with self.assertRaises(ValueError):
            observe(raw, NONCE, left, top, float("nan"))
        # These saturated samples preserve the entire previous red-only decoded pattern.
        for x, rgb in ((4, b"\x00\xff\xff"), (84, b"\xff\x00\x00")):
            set_color(x, 10, rgb)
            with self.assertRaisesRegex(ValueError, "Unreadable"):
                observe(raw, NONCE, left, top, density)
            set_color(x, 10, b"\x00\x00\x00" if x == 4 else b"\xff\xff\xff")
        set_color(4, 10)
        with self.assertRaisesRegex(ValueError, "guards or parity"):
            observe(raw, NONCE, left, top, density)
        raw[:] = b"\x80" * len(raw)
        with self.assertRaises(ValueError):
            observe(raw, NONCE, left, top, density)


if __name__ == "__main__":
    unittest.main()
