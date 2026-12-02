# iOS Sheet rendering clock diagnostic

The diagnostic extends the Sheet close fixture from `cd93e8d`. Its native patch targets published `nsh-platform-ios` 0.7.0 at `3f8ecd8`.

- `nsh-0.7.0-sheet-motion-trace.patch` adds the gated renderer trace, with tags bound to the native modal and actual source input.
- `prepare_sheet_host.py` uses P3's private crate extraction and exact generated Cargo host/target interception, with hashes for the crate, patch, staged files and built simulator host. This copy does not request P3 touch or lifecycle hooks. A per-invocation nonce and build receipt distinguish two serial fixture launches from earlier runs.
- `run_contract.py` and `contract_tests.rs` compile the exact bounded Rust module against mock UIKit/CA APIs. `test_prepare.py` checks the genuine pinned archive and independent Cargo resolver rejection paths.

## Single build invocation for a future macOS diagnostic

Stage a disposable clean Foundation checkout of this diagnostic branch. Use an existing downloaded/verified 0.7 SDK, an already selected and booted simulator, and an empty evidence directory.

```sh
python3 -B "$probe/prepare_sheet_host.py" --archive "$crate" --check
python3 -B "$probe/prepare_sheet_host.py" --archive "$crate" --project "$checkout" \
    --foundation-revision "$frozen_sha" --receipt "$evidence/host.json" -- \
    python3 -B scripts/ui-baseline/native_motion.py --platform ios --device "$udid" \
        --case sheet-close --ios-sheet-codecs --ios-sheet-trace --output "$evidence"
```

Both codec fixtures run the existing native close action in one generated host build. The first native ready checkpoint has a 55-minute cold-start deadline and the second has a two-minute readiness deadline after the first recorder finishes. A readiness timeout stops the owned native test process group, writes the failure report, and preserves the verbose native build log. The opt-in workflow has an 80-minute job limit to leave room for boot, capture and artifact upload. Motion checks still use the existing recorder limits.

`host.json` records whether the scoped build produced a verified executable receipt and retains the diagnostic exit code. Keep it together with the simulator boot log, `startup.log`, `native-test.log` and the two trial folders.

Before each existing simctl recorder starts, the optional archive matches a single fresh live host PID by the launch nonce and the ready screenshot's filesystem interval. It verifies the process executable name and pins the simulator app temporary directory with its original descriptor. On completion it reads that PID's original native CSV from that descriptor, verifies the window/scene identity against the saved ready receipt, and saves both files as-is. Each trial records the device, nonce, PID, window, scene and copy hashes in `presentation-trace.json`. Binding and archival failures produce a diagnostic reason. The sidecar cannot alter capture status, frame selection or comparison thresholds. The first macOS run still needs to verify filesystem timing, temporary directory visibility, and the native process name on the runner.

## What the trace measures

Only the UIKit `PressRecognizer` dispatch for the real `sheet-corner-close` arms the diagnostic. It requires unique `sheet-panel` and `sheet-overlay` views in the same mounted modal, window, scene and mounter. The close button must be a native descendant of that panel, and both model opacities and the panel translation must describe the stable opened state. Each frame rechecks the original identities, including the native object addresses. Display link timestamps are captured on the existing selector before a potentially deferred mounter callback. Presentation-layer values are observed before that callback's model update, and current model values are sampled directly after it. The 64-row buffer records only while that original Sheet is attached. The settled screenshot flushes the buffer after the existing UIKit screenshot and only marks capture complete if both views are detached on the original window. Partial or unavailable reports cannot justify conclusions.

The native timestamps are Core Animation seconds and relative order. The approved motion evidence still uses the original native video PTS and the unchanged existing physical selector and 3% comparison. `Complete` means a coherent trace and detachment, not proof that any frame reached hardware scanout. Several real, distinct translated/fading presentation-layer poses with missing video poses are evidence of a discrepancy between layer presentation and export. Visible-like state is still insufficient to prove actual composed screen presentation. Model-only progress with nil presentation values yields no display conclusion. Sparse ticks, wrong/missing target identity, wrong endpoint source, duplicate presentation values or incompatible timing all remain inconclusive. Rendered Layer/UIView snapshots, a new diagnostic visual overlay and Metal presented callbacks cannot stand in for the existing whole-screen recording.

Linux validates the pure contract and published patch input. The UIKit glue, simulator temp-file handoff, one-build path and diagnostic timing overhead still need one explicit macOS run.

Run `python3 -B run_contract.py <crate>` to compile the extracted module against mock UIKit and `python3 -B test_prepare.py <crate>` to verify the Cargo resolver contract.
