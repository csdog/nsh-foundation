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

On Android the fixture keeps the completed closed window alive until it receives its own `recording-archived` acknowledgement, with a 38-second limit after the settled PNG. The host waits for that PNG to finish writing and retains the live surface for 1.5 seconds before stopping the verified recorder. It acknowledges only after finalizing and archiving the original MP4. A broken or timed-out recorder still retains any available original or partial bytes.

The last original frame is matched to the native completed closed screenshot at its original PTS. It must retain the completed caption ink outside the phase marker and match both neutral backdrop and former panel surfaces. A green square or an earlier closed control frame cannot satisfy this check. The tail verifies a closed endpoint and leaves sampling through the transitions unverified.

The three recorders run in order in the same native build. Their original PTS and first-frame analyses run after capture, so an analysis failure leaves the valid siblings and failing originals available and returns a failure overall. On transport or native child loss, stop capture and retain `recorder-adb.log`, any complete original and any `gesture.mp4.partial` bytes. Motion remains unverified.

## Android ordinary tail and presentation timeline

Add `--ordinary-frame-timeline` to the Android command above to run only the ordinary case from one build. Its input, Sheet component, recorder and closed-tail acknowledgement use the same path. The sidecar asks only for the existing 12-second SurfaceFlinger FrameTimeline provider. Host queries take place before opening and after the original MP4 is archived. Setup, stop or provider failures leave the original video and tail report available.

The managed API 35 workflow permits one Pixel Launcher ANR recovery before the recorder or input handshake starts. It requires matching focused system-alert and visible NSH activity identities from InputDispatcher and Window Manager, then verifies the original boot, PID and activity token and checks two consecutive focus confirmations after stopping the launcher. The original display before and after, raw observations and audit JSON stay with the take. Recording starts only after the fresh display passes the existing Ready pixel check.

When the first InputDispatcher query exits 255 with either the observed 4096-byte truncation or no bytes, the diagnostic preserves the original direct log. It uses a private device-local file and ADB Sync to pull each full snapshot within the same pre-input budget. It checks the owned boot and Native Shell PID before the initial query and again before stopping the Launcher. A truncated or timed-out guest response, an unrelated ADB failure, or loss of the pre-input handshake retains the failed audit and prevents recording.

Read the report's `closed_after` first. Then pick two consecutive original frame indices bracketing one phase gap in the same video and run the existing present parser on the `sheet-diagnostic-ordinary` subdirectory:

```sh
python -B scripts/ui-baseline/android_sheet_close_present.py "$attempt/sheet-diagnostic-ordinary" \
  --trace-processor "$trace_processor" --after-frame "$first_raw_frame" --before-frame "$last_raw_frame"
```

The parser binds the exact original MP4 and embedded BOOTTIME sample clock, raw trace, configuration and endpoint PNGs to the same manifest. It checks a stable device boot and host PID, one DevActivity window and uniquely matched display tokens at the bracketing frames. Trace loss, insufficient trace coverage or ambiguous endpoints leave attribution unverified. An interior display without an encoded sample establishes a recording gap for that take. Without an interior display the trace cannot determine why the window did not present. The sidecar does not certify performance equivalence or change the baseline gate.

## Android rendering stages

Select `platform=android`, `mode=motion`, and `case=sheet-mobile-render-trace`
on the source workflow. This runs the same ordinary case once on the managed
emulator. The bounded trace adds SurfaceFlinger graphics buffer events and
stock Android `gfx` and `view` atrace categories with the Native Shell app
enabled. Each provider writes to a separate buffer. The original video,
configuration, provider receipts and raw trace remain in the attempt archive.

Inspect the original video and trace to identify the Sheet layer and two
original frames close to its actual displays. Supply their 1-based indices,
the exact source SHA and the inspected layer name without the `TX - ` prefix.

```sh
python -B scripts/ui-baseline/android_sheet_render_stages.py "$attempt/sheet-diagnostic-ordinary" \
  --trace-processor "$trace_processor" --source "$source_sha" \
  --after-frame "$first_raw_frame" --before-frame "$last_raw_frame" --layer "$sheet_layer"
```

A render-stage report requires a healthy trace and clock snapshots tying the
trace to BOOTTIME. Each display anchor must match one exact layer, graphics
buffer and frame with original queue, acquire fence, latch and present events.
The final anchor also requires the app's Choreographer slice and one matching
HWUI draw subtree. An app vsync token can span multiple windows. The matching
subtree must carry the same VRI and transaction frame number and contain the
graphics queue timestamp in the transaction's `queueBuffer` ancestry. Trace
loss or ambiguous event ownership leaves the diagnosis unverified.

The report records elapsed time up to the matching draw, queue and actual
present, with any observed AEMU driver slices on that draw. These wall-clock
intervals leave CPU and GPU scheduling attribution undetermined. Continue to
use the original consecutive-frame attribution and published motion gate
for acceptance.

### Guest thread scheduling

Dispatch the same Android renderer case on
`baseline-mobile-sheet-sched-trace`. This adds only `sched_switch` and
`sched_waking` to the existing 12-second trace. Keep the normal recording and
choose original frames as above. Pass `--scheduling` to the render-stage
parser. It requires the declared events, positive switch and wake records,
zero ftrace losses, and continuous state coverage for the verified app main
and RenderThread slices. The report lists the time in each guest thread state,
including the main thread's `postAndWait` and the shared renderer's preceding
draws and AEMU spans. Host CPU and GPU attribution still requires separate
evidence. Use the same original-frame acceptance criteria.
