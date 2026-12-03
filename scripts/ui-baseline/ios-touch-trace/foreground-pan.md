# Foreground UIKit Carousel pan witness

This diagnostic captures the stock Carousel scroll recognizer receiving UIKit
cancellation while its original window and scene stay visible. The existing
Home run remains the evidence for a raw UIWindow touch cancellation.
The foreground MOV can establish a separate visual return. Its frames do not
establish what happened during the Home interruption.

Use a disposable checkout and a booted exact iPhone Simulator UDID with a
fresh NSH app container. The pinned NSH distribution, Cargo, FFmpeg, and
the published nsh-platform-ios-0.7.0 crate are required.

    scope=scripts/ui-baseline/ios-touch-trace
    python3 -B "$scope/prepare_host.py" --archive "$crate" --foreground-pan --check
    python3 -B "$scope/prepare_host.py" --archive "$crate" --project "$PWD" --foreground-pan -- \
      python3 -B "$scope/foreground_pan_witness.py" --project "$PWD" --udid "$udid" --output "$out"

The diagnostic branch can run the same capture with `ui-baseline.yml` using
`platform=ios`, `mode=motion` and `case=carousel-foreground-pan-diagnostic`.

The standard `dragAndHold` moves the real Carousel scroll view. After the held
PNG, the simulator-only diagnostic uses the same NSH digitizer queue,
window context, and contact as the drag. It sends one `kIOHIDDigitizerEventCancel`
on both the collection and its finger at the last observed position, with no
separate lift, recognizer toggle, or scroll offset command. The contact
states stay as reported on the preceding move. Apple's driver defines
cancellation on the [collection](https://github.com/apple-oss-distributions/IOHIDFamily/blob/777ccd9698845aadf711e32d843c8c9b777431d9/IOHIDFamily/IOHIDEventDriver.cpp#L3675-L3679)
and [finger](https://github.com/apple-oss-distributions/IOHIDFamily/blob/777ccd9698845aadf711e32d843c8c9b777431d9/IOHIDFamily/IOHIDEventDriver.cpp#L4190-L4197).
UIKit recognition of this exact simulator packet remains a runtime check.

The verifier requires a true raw `UITouchPhase.cancelled` for the same window,
scene and touch. At that event's entry to the window it also checks the held
offset of the still-dragging stock scroll view. The stock pan must independently
report cancellation before the restored position. The full-size original MOV
must show the before and held poses, two distinct positions returning, and
the resting pose. The native observation clock and original MOV PTS are
independent. Missing delivery, an early lift, a changed owner, obscured frames,
or an immediate reset with no visible intermediate poses remains unverified.

After the pinned Cargo build, the foreground pilot records deadlines and
outcomes for the simulator's exact startup commands. A timeout in device
discovery, boot, boot status, or install permits one retry with the same
staged host and simulator only while the first attempt has no launch or
native evidence. The first attempt remains in the output root, with a fresh
fixture and receipts under `warm-retry`. Both attempts check the original
host binary SHA-256 before any recording permit. A launch or capture failure
keeps its evidence and ends the pilot.

### Presentation-layer observation

The opt-in simulator host uses a passive display link on UIKit's main run
loop from the original touch start to the restored PNG. The callback leaves
the system cadence unchanged. It samples the original scroll view's model
offset, model layer bounds, and presentation layer bounds. The link stops
after three seconds or 300 samples. It makes no redraw, offset, or animation
requests. The host checks the same focused scene, scroll view, and stock pan
throughout. The report also checks that the observed presentation layer
resolves to the original model and follows both the initial and held poses.
The original display-link timestamps and Core Animation observation clock
are retained with the samples. [CADisplayLink](https://developer.apple.com/documentation/quartzcore/cadisplaylink) ·
[CALayer presentation](https://developer.apple.com/documentation/quartzcore/calayer/presentation())

The original true HID run measured 38 points of stock model offset at UIKit
cancellation delivery and zero at the stock pan callback 2.447 milliseconds
later. Its last held video frame and first resting video frame were 253.333
milliseconds apart. The display observer can find a presentation-layer
intermediate pose that this video interval missed, or report that the first
post-cancellation callback already saw rest and the layer stayed there with
no callback gap over 35 milliseconds in the first 200 milliseconds. A missed
sample or sub-cadence transition remains possible. These are app-side layer
observations. The original full-size video still has to show two distinct
return poses to pass. [Original HID run archive](https://github.com/csdog/nsh-foundation/actions/runs/46999669733/artifacts/15672196101)

Native Shell 0.7 uses UIKit's scroll delegate target offset to snap an
ordinary drag. The drag-end observer emits scroll events. The actual
UIKit cancellation and compositor path remain observations of the stock
framework. [Pinned UIKit delegate source](https://docs.rs/crate/nsh-platform-ios/0.7.0/source/src/target.rs)
