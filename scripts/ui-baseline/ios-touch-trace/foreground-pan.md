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

The test uses its regular dragAndHold to move the real stock scroll view.
After the held screenshot bytes have been read, an opt-in simulator hook asks
UIKit to disable that same active pan. The hook traces the genuine target
action and native geometry and offsets. The original app and UIKit still
choose where the scroll view ends. The test releases the finger in cleanup,
after the host archives the native receipts and finishes the recorder.

The verifier requires one continuous raw UIKit contact on the recorded window,
the stock pan's real cancelled action during that contact, unchanged scene and
view identities, and restored offsets before cleanup. It checks original MOV
PTS and matches the native rail before, held, at two distinct points returning,
and at rest. It keeps the UIKit observation clock and MOV PTS independent.
This verifies the ordered original samples. A measured cancellation-to-recoil
interval or a complete presentation cadence would require independent clock
alignment. A missing callback, missing recoil poses, obscured samples, or early
lift stays unverified.
