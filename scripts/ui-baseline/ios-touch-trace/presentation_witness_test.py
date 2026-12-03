"""Checks for admitting only clocked samples from the verified native pan."""
import json
import unittest

from presentation_witness import verify_presentation


def trace(*, transitioned=False):
    owner = {"pid": 367, "window": 1101, "scene": 1102, "touch": 1103, "scroll": 1104, "pan": 1105}
    native = [
        dict(owner, phase=phase, ca_s=clock, x=x, y=0)
        for phase, clock, x in (
            ("began", 0.99, 0), ("request", 1.20, 38), ("cancel-delivery", 1.21, 38),
            ("cancelled", 1.212, 0), ("restored", 1.61, 0),
        )
    ]
    samples = []
    for i in range(1, 49):
        now = 1 + i / 100
        model = 38 if 1.10 <= now <= 1.21 else 0
        presentation = {22: 23, 23: 13}.get(i, model) if transitioned else model
        samples.append({
            "ca_s": now, "display_timestamp_s": now - 0.004, "target_timestamp_s": now + 0.006,
            "model_offset": [model, 0], "model_bounds": [model + 4, 3],
            "presentation_bounds": [presentation + 4, 3], "presentation_model": 1106,
        })
    return dict(owner, model_layer=1106, complete=True, version=1, started_ca_s=1, samples=samples), native


def verify(data, native):
    return verify_presentation((json.dumps(data) + "\n").encode(), native)


class DisplayPresentationWitness(unittest.TestCase):
    def test_reports_rest_or_transition_separately_from_movie(self):
        data, native = trace()
        direct = verify(data, native)
        self.assertEqual(direct["status"], "at-rest-at-first-sampled-callback")
        self.assertEqual(direct["intermediate_presentation_samples"], [])
        self.assertEqual(direct["first_post_cancel_sample"]["presentation_offset"], (0, 0))
        data, native = trace(transitioned=True)
        captured = verify(data, native)
        self.assertEqual(captured["status"], "presentation-transition-sampled")
        self.assertEqual([row["presentation_x"] for row in captured["intermediate_presentation_samples"]], [23, 13])

    def test_gaps_do_not_establish_immediate_rest(self):
        data, native = trace()
        data["samples"] = [row for row in data["samples"] if not 1.22 <= row["ca_s"] <= 1.27]
        result = verify(data, native)
        self.assertEqual(result["status"], "unverified")
        self.assertGreater(result["largest_callback_gap_s"], 0.06)

    def test_wrong_owner_stale_layer_and_old_or_missing_sample_fail(self):
        for key, value in (("touch", 2001), ("scroll", 2002), ("pan", 2003), ("complete", False)):
            data, native = trace()
            data[key] = value
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, "another native target"):
                verify(data, native)
        for key, value, reason in (
            ("presentation_model", 2106, "original scroll model layer"),
            ("target_timestamp_s", 0.5, "timestamp is stale"),
            ("presentation_bounds", None, "presentation offset is unavailable"),
            ("model_bounds", [999, 3], "Layer bounds do not track"),
        ):
            data, native = trace()
            data["samples"][23][key] = value
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, reason):
                verify(data, native)
        with self.assertRaisesRegex(ValueError, "missing or incomplete"):
            verify_presentation(b'{"version":1', native)
