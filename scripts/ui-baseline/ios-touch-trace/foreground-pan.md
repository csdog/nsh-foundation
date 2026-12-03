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

The diagnostic installs a single pinned simulator host and opens two
separate test sessions on the same UDID. Each session has a fresh host PID,
its own raw PNGs and MOV, and its own recorder and clock receipts. The
ordinary lift uses the existing short drag and the unmodified UIKit Up.
The host verifies the original UIKit `.ended` chain and stops its recorder
before authorizing the next app launch. The foreground Cancel flag is
enabled only for that one launch. The baseline Carousel layout and the
strict return-pose verification are the same for both trials. Ordinary
lift keeps the existing 200 ms hold before Up. Foreground cancellation
still begins after the held PNG, so the two holds do not measure the same
timing.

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
