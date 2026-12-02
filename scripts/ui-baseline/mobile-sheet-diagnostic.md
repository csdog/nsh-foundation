# Mobile Sheet reversal and reduced-motion pilot

Run this diagnostic manually on a dedicated emulator or simulator from one isolated checkout. The existing mobile baseline routes and published checkpoints keep their original inputs.

```sh
python -B scripts/ui-baseline/mobile_sheet_diagnostic.py \
  --platform android --device emulator-5554 --output target/sheet-diagnostics
```

Use `--platform ios` with an explicit simulator UDID on macOS. The command starts one Native Shell test build with ordinary, reverse and reduced tests in order. It keeps each original recording, original and best-effort PTS, native screenshots, the position of both markers, and JUnit. The native fixture opens the public Sheet through its trigger. Its app-owned task calls `Sheet::close` after a real frame clock reaches 90 ms for reversal or 700 ms for the ordinary and reduced cycles. Only the reduced case sets Native Shell's `reducedMotion` option. Because `app.press()` waits for stability, the ordinary and reduced cycles latch the positive layout of the Sheet's own body while it is open. The driver requires that latch and then verifies the panel and dialog are gone. Visible mount and motion still require the original recording. The recorder's existing Android and iOS startup behavior is reused.

## Evidence required before a motion verdict

- Review source frames with their original ordered PTS. The left strip uses 11 vertical cells for a black guard, eight counter bits, even parity and a white guard. It must be readable through the modal scrim and advance across captured frames. A color square above it marks the open request in yellow and close request in blue. Match both markers in the original recording to calibrate logical layout coordinates against display pixels. The color changes bracket requests on the recording timeline.
- Use the same build, simulator configuration, recorder and diagnostic content for all three modes. For ordinary open and close, require correct endpoints, an advancing counter and adjacent raw PTS gaps no greater than 50 ms across each input interval plus 100 ms of context on each side. Both directions must record a genuinely displaced and fading Sheet panel. Measure its left edge independently of the scrim and outside the marker area.
- In reversal, require at least two distinct visible panel positions moving left before the close request and two moving right afterwards, with at least 2 px of motion in each direction at the same 660 px analysis width. Confirm the panel never reached the fully opened endpoint before reversing, then verify teardown and the original closed pose. Timing that reaches the fully opened endpoint or misses a direction leaves the motion result unverified.
- In reduced motion, require the same original counter and PTS coverage at both requests and all open and closed endpoints. Under those conditions report whether any intermediate moving or fading pose was observed. Screen recordings are sampled evidence. An obscured marker, repeated frame or missing intermediate frame in the ordinary control makes the reduced-motion result unverified.

This prototype archives evidence and reports motion as `unverified`. It checks original timestamp integrity, but its whole-clip gap statistic does not certify cadence in either transition interval. Confirm visibility and the motion criteria with real simulator recordings before integrating automated classification. These artifacts bypass the regular baseline publication workflow.

The manual Android recorder bounds its PID handshake, signal, finalization, pull and cleanup. It checks the guest recorder's exact original command and unique output path before acknowledging transport or signaling. The test waits for this per-case acknowledgement, then holds the closed fixture for one second before input. The receipt establishes live recorder ownership.

The native screenshot taken immediately before input carries the exact Ready caption's layout and viewport size in its filename. Offline, the first original video frame must retain at least 70% of the native caption's dark pixels in that centered region. Native ink uses a 40-level luma difference from the local light backdrop and video ink uses 32. Both local backdrops must be flat and within 18 luma levels of each other. The first frame must also distinguish itself from the settled native screenshot in the content area outside the left marker and system bars. The report retains the original PTS, caption region, ink match, and endpoint errors. This observation leaves motion cadence unverified.

The three recorders run in order in the same native build. Their original PTS and first-frame analyses run after capture, so an analysis failure leaves the valid siblings and failing originals available and returns a failure overall. On transport or native child loss, stop capture and retain `recorder-adb.log`, any complete original and any `gesture.mp4.partial` bytes. Motion remains unverified.
