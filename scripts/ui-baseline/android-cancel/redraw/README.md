# Android Drawer redraw diagnostic

This candidate extends the manual Android Drawer cancellation probe. It uses a private development Java runtime for the pinned Pixel 6 API 35 emulator.

Run `stage-runtime.sh` with the pinned Android 0.7.0 crate, its installed distribution's runtime root, and a fresh private output directory. It patches and compiles only the SDK Java sources. The Native Shell 0.7 test launcher honors `NSH_RUNTIME` and takes the staged `android/dev/classes.dex` while building its regular Rust test host.

In a disposable copy, declare `NSH_DRAWER_REDRAW_PROBE` under `capabilities.process.env` in `nsh.json`. Set that variable to a fresh 32-character lower-case hexadecimal nonce in the process environment. Point `NSH_RUNTIME` at the staging output and invoke the existing `--android-drawer-cancel` diagnostic. The Android 0.7 development host receives the environment variable only when it is declared by its application config. Keep these launch settings out of the tracked app config.

The hook observes the unmodified event after native modal dispatch. It requires the unique shown Drawer panel and handle on the exact topmost focused Dialog, with the same native objects and window token. The initial contact must be inside that handle. The following ten MOVE samples must match the original vertical path and `downTime`. The first redraw request is scheduled 550 ms after dispatching the tenth MOVE, to track the injector's quiet hold. The hook refuses a MOVE timestamp before DOWN, in the future, or already 550 ms old. The redrawing stops at the first subsequent event, focus loss, detach, ownership mismatch, or deadline. The stationary trial does not request redraws.

Apply the patch to a temporary copy of the pinned SDK Java sources. Run the source integration check with `java CheckModalHost.java ORIGINAL/ModalHost.java PATCHED/ModalHost.java` from this directory. The check parses both real SDK files and checks the unique callback and the existing touch, focus and detach code.

The dedicated workflow case is `drawer-cancel-redraw-probe`. Dispatch `ui-baseline.yml` on `baseline-android-drawer-redraw-probe` with `platform=android` and `mode=motion`. The managed emulator checks run before the stager. The wrapper retains the attempt nonce, the exact Perfetto configuration with both graphics providers on their own buffer, and the original filtered `NshDrawerRedraw` log output. The standard Drawer recorder retains the original combined Perfetto trace and MP4. Check that the logged nonce, PID, dialog and actual DOWN identify the calibrated trial. A Java commit callback confirms the callback only. Android 15's ViewRootImpl posts it even when its internal producer flag is false. Verify a new queue, latch, and presentation on the exact Drawer layer separately, then look for its expected +472 px pose on a new original MP4 PTS inside the unchanged primary screenshot BOOTTIME interval. Only the existing verifier can accept the raw sample.

The wrapper can make one warm retry for the exact pre-input recorder/offline failure. It requires the original ready images, exact failing native receipts, no artifacts after the `before.png` gate, a separate offline ADB observation and an intact bounded guest journal from the same boot. The journal must contain the matching native host connection reset and adbd offline records, with no recorded app crash or ANR. It is written on the guest from before app startup so a brief ADB loss does not truncate it. Missing coverage, a rotated journal or an emulator that stays offline ends the attempt. The wrapper archives the entire failed session under `first-attempt` before restarting the owned emulator. The second capture uses the staged runtime and warm build, a new boot and nonce, and separate evidence.

## Standalone Android Drawer

Dispatch `ui-baseline.yml` on `baseline-android-drawer-standalone` using
`platform=android`, `mode=motion`, and `case=drawer-cancel-standalone-probe`.
On `main`, use the same inputs and supply the published baseline commit SHA
when recapturing approved visuals after publication.
One Native Shell test invocation opens the existing Swipe Handle demo in three
separate app sessions without the documentation shell. The disposable
`nsh.json` names that entry so Native Shell 0.7 forwards the staged runtime
nonce through the test launch. The wrapper restores the original config on
exit. The recorder and offline verifier use the same raw receipts and layout. The report
identifies the standalone fixture. The real documentation route retains its
separate dispatch and recovery behavior.

The standalone route checks the original app-window PNGs and the 1080×2400
display at 2.625× before injecting each gesture. If the viewport mapping or
original PNGs fail the existing handle registration, capture stops before input.
The app-window PNG and full original MP4 are retained without cropping. The
same detached guest journal can verify transport loss before injection. The
legacy retry signature recognizes the exact 4096-byte cutoff from the earlier
direct window dump. The current standalone route buffers the dump on the guest
and requires its full InputDispatcher tail before promoting the pulled file.
On `main`, a failed buffered pull may use the same warm recovery if the
first trial left no partial or promoted local window snapshot and its cleanup
failed for the same exact guest file. The independent recorder disconnect,
same-boot guest reset and offline events, and owned-emulator checks still
apply. Any evidence of injection or later capture prevents a retry.

Before building the standalone fixture on a managed `main` dispatch, the
wrapper verifies Pixel 6 geometry and fixes the SystemUI clock and icons
without changing Wi-Fi or the 128 px status-bar inset. It compares the hidden
status-bar scanlines from two full original PNGs to the
[positive-control calibration](https://github.com/csdog/nsh-foundation/actions/runs/47003612992/artifacts/15671196982).
The receipts under `systemui-initial/` record the source, archive, and scanline
SHA-256 values. A warm retry archives them with the first attempt and checks
the persisted icon settings and the new boot under `systemui-warm-retry/`.

For review and publication, run
`python3 scripts/ui-baseline/verify_android_drawer_cancel.py ARCHIVE --source SHA --standalone --repeat REPEAT_ARCHIVE`.
Both captures must pass the existing standalone input, original settled-window,
and video checks on the same source and geometry. The repeat check compares the
nine full original before, held-display, and settled PNG files byte for byte
and records both archive and image checksums.

## Standalone no-app SystemUI restart experiment

The dedicated hosted diagnostic branch is
`baseline-android-drawer-systemui-restart`. Its workflow inputs are
`platform=android`, `mode=motion`, `case=drawer-systemui-restart-preflight`,
`device=emulator-5554`, and
`baseline_revision=e3af922664e58e4b3c879d4d78145880f94764ad`.

The experiment starts with stock Pixel 6 configuration and an owned
disposable userdebug AVD. It can signal only the verified SystemUI process and
only after reproducing the [historical left-inset failure](https://github.com/csdog/nsh-foundation/actions/runs/47120055420/artifacts/15731140293)
in two original complete PNGs. This requires the original off-calibration
status-bar pixels, visible 128 px system bar, left cache inset of 0, resolved
50 px padding, persisted icon settings, and adjacent same-process receipts.
A healthy or ambiguous starting state ends the experiment before the signal.

The diagnostic allows one SystemUI process replacement on the same boot and
checks the original approved calibration again. It saves both full capture
pairs and the identity and timing receipts under `systemui-before-restart/`
and `systemui-after-restart/`. Success shows environment recovery only. The
ordinary standalone Drawer still requires two independent gesture captures with
the original input, video, and full unmodified PNG checks.
