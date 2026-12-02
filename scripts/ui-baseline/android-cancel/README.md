# Offline Android Drawer cancellation verification

Pass the original Actions ZIP and its exact capture source SHA to the verifier. It requires Pillow, `ffprobe` and `ffmpeg`. Use `TMPDIR` for the temporary decode directory if needed.

```bash
python -B scripts/ui-baseline/verify_android_drawer_cancel.py evidence.zip --source FULL_SOURCE_SHA > verification.json
```

The JSON binds the three passing native tests and the original files to the named capture. The API 35 Perfetto parser joins each injected event to the target window dispatch, then joins its socket write, client receipt, client `FINISHED` and server acknowledgement. The held PNG must lie entirely after the app sends `FINISHED` for the last nonterminal input and before terminal dispatch. The separate Winscope reader requires every original video PTS to fit its paired device timestamp within one MP4 tick plus 1µs. It reports offending frame indices and timestamps without accepting a partial clock match.

The moving CANCEL must show the displaced grip and return to the original open Drawer. The matching UP must dismiss it. A stationary CANCEL must preserve the panel pixels in its original held PNG. A sparse stationary recording may have no frame while the contact was active. The held PNG supplies the stationary witness in that case.

Exit 0 means all three trials verified, 1 means invalid archive provenance, and 2 means that at least one trial remains unverified. Video pose observations are still reported when the full clock fails. They do not supply independently clocked motion evidence for that trial. This verifier does not change capture, CI or baseline files.

The verifier accepts up to 128 ZIP entries, 16 MiB compressed and 32 MiB uncompressed. Each trial must use the same measured geometry and mapped touch path. Each original video may contain at most 900 frames, with a 30-second streaming decode deadline.

The Drawer diagnostic requests a three-second live recording tail after the native settled PNG. Recorder finalization, MP4 and trace transfer, and PTS extraction share a 26-second host deadline so the native fixture can receive the result within its 30-second wait. Interrupted files keep a `.partial` suffix. The original MP4, `recorder-process.json` and `recorder-adb.log` are retained when available during a capture failure. Recorder lifetime helps explain missing frames. Motion verification still requires the original video poses and paired clocks.

The Drawer capture can include a second InputDispatcher snapshot after the original settled PNG and recorder stop. The receipt ties the snapshot to the exact source, session, trial, live recorder and original settled PNG. UP must retire the exact input window and focus the other original NSH activity window. CANCEL also requires the original focused Drawer after settlement when this receipt is present. The raw device clock brackets must follow the target terminal acknowledgement. The original video still needs a matching held sample inside the primary screenshot bracket.

The moving Drawer trials wait 600 ms after the last MOVE before requesting `held-display.png`. A second request, at least 120 ms after the first returns, writes `plateau-display.png` with its own clock bracket. The host acknowledges the core archive before attempting the bounded transfer of the second screenshot. The optional `hold_plateau` observation requires both original screenshots to show the same fully displaced Drawer and both brackets to fit inside the same verified input stream. Missing or unreadable supplemental files leave that observation unverified. The original video gate still uses the first screenshot and its own bracket.

The optional `encoded_hold_advisory` records a fully displaced original MP4 sample and its next original sample when the packet duration covers both independent PNG brackets. It describes encoded playback. Only an actual original sample inside the first PNG bracket satisfies the moving video gate.

The trace field numbers are pinned to [Perfetto v52](https://github.com/google/perfetto/tree/v52.0/protos/perfetto/trace). Replay against another Android trace schema needs independent validation.
