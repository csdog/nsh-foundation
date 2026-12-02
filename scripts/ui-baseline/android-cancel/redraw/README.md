# Android Drawer redraw diagnostic

This candidate extends the manual Android Drawer cancellation probe. It uses a private development Java runtime for the pinned Pixel 6 API 35 emulator.

Run `stage-runtime.sh` with the pinned Android 0.7.0 crate, its installed distribution's runtime root, and a fresh private output directory. It patches and compiles only the SDK Java sources. The Native Shell 0.7 test launcher honors `NSH_RUNTIME` and takes the staged `android/dev/classes.dex` while building its regular Rust test host.

In a disposable copy, declare `NSH_DRAWER_REDRAW_PROBE` under `capabilities.process.env` in `nsh.json`. Set that variable to a fresh 32-character lower-case hexadecimal nonce in the process environment. Point `NSH_RUNTIME` at the staging output and invoke the existing `--android-drawer-cancel` diagnostic. The Android 0.7 development host receives the environment variable only when it is declared by its application config. Keep these launch settings out of the tracked app config.

The hook observes the unmodified event after native modal dispatch. It requires the unique shown Drawer panel and handle on the exact topmost focused Dialog, with the same native objects and window token. The initial contact must be inside that handle. The following ten MOVE samples must match the original vertical path and `downTime`. The redrawing stops at the first subsequent event, focus loss, detach, ownership mismatch, or deadline. The stationary trial does not request redraws.

Apply the patch to a temporary copy of the pinned SDK Java sources. Run the source integration check with `java CheckModalHost.java ORIGINAL/ModalHost.java PATCHED/ModalHost.java` from this directory. The check parses both real SDK files and checks the unique callback and the existing touch, focus and detach code.

Before the one-device experiment, use `adb -s emulator-5554 shell perfetto --query` to confirm both graphics sources below. Append this fragment to `scripts/ui-baseline/android-cancel/input-trace.textproto` in the disposable copy so the existing probe starts these sources with each trial's input trace.

```textproto
buffers { size_kb: 8192 fill_policy: RING_BUFFER }
data_sources {
  config { name: "android.surfaceflinger.frametimeline" target_buffer: 1 }
}
data_sources {
  config { name: "android.surfaceflinger.frame" target_buffer: 1 }
}
```

Use `adb -s emulator-5554 logcat -d -v threadtime -s NshDrawerRedraw:I` after the attempt and retain the raw `NshDrawerRedraw` log entries with that attempt's input and graphics trace. Check that the logged nonce, PID, dialog and actual DOWN identify the calibrated trial. A Java commit callback confirms the callback only. Android 15's ViewRootImpl posts it even when its internal producer flag is false. Verify a new queue, latch, and presentation on the exact Drawer layer separately, then look for its expected +472 px pose on a new original MP4 PTS inside the unchanged primary screenshot BOOTTIME interval. Only the existing verifier can accept the raw sample. Stop after one scoped attempt if any link is missing. There is no real-device evidence for this candidate yet.
