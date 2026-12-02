# Same-window Windows Sheet renderer timings

This manual diagnostic extends held Windows Sheet source `b48883a` and pinned Native Shell renderer 0.7.0. The timing patch applies to the published `nsh-platform-windows` crate at `3f8ecd8`. It builds only into the development host. The existing held 1028×749 client, 96 DPI preflight, input timing, WGC streams, Desktop Duplication, PresentMon and 0.5% pixel threshold are unchanged.

Run in a disposable clean Windows Foundation checkout with the same built probes and pinned PresentMon binary as the held desktop experiment. It needs an existing downloaded crates.io `nsh-platform-windows-0.7.0.crate` and an empty `target/ui-motion/windows/sheet/renderer-timing` path.

```powershell
pwsh -NoProfile -File scripts/ui-baseline/build-wgc-sheet-probe.ps1 -DesktopDuplicationSmoke
python -B scripts/ui-baseline/windows-sheet-timing/run.py --archive $crate --check
python -B scripts/ui-baseline/windows-sheet-timing/run.py --archive $crate --foundation-revision (git rev-parse HEAD) --probe target/wgc-sheet-probe/wgc-sheet-probe.exe --presentmon target/wgc-sheet-probe/PresentMon-2.3.1-x64.exe --desktop-duplication-stream target/wgc-sheet-probe/nsh-desktop-duplication-smoke.exe
```

The wrapper checks the published archive and patch hashes and stages the renderer in a private directory. Its temporary project Cargo configuration redirects only that crate during the existing one-build test. It refuses to replace an existing project Cargo config. After the capture it verifies that the generated Windows host's resolved dependency graph uses the staged crate with the development feature.

The native test screenshot hook binds the actual screenshot HWND on the first of the unchanged before/open/settled actions. It saves up to 2,048 raw timing rows after open and again after settled. There are no file writes inside timed renderer calls. Each row preserves the original QPC begin and end. The header identifies the screenshot drawable and its owning Surface HWND. `ticker` and `deadline` identify timing on that Surface. Draw and Present are recorded only for the exact target HWND, through the surface or app-window render path. `swap-ready` and `swap-deferred` record the existing back-buffer readiness check. `draw` and `present` bracket the actual drawing call and swap-chain Present or Present1 call. The report verifies successful Present activity and the same PID, HWND and frequency in the WGC metadata. Each native screenshot time must precede its host-observed marker and acknowledgement. The compositor may already have returned its latest frame before the host requests the checkpoint. Missing, mismatched and truncated traces remain unverified.

Correlate the raw CSV to the existing PresentMon submission and WGC/DD output timing. Busy draw or present intervals, repeated swap deferrals, and gaps before the surface frame are different observations. This sidecar does not distinguish a DWM ticker wait from scheduling delay before the surface receives the tick, and it does not prove when a present reached the desktop or hardware scanout. Use the original WGC checkpoint PNGs and thresholds to decide baseline eligibility.

## Offline correlation

Use the unpacked workflow artifact root containing `sheet/`. The analyzer reads trace metadata and timing logs. It needs neither a Windows runner nor the large BGRA streams.

```sh
python -B scripts/ui-baseline/windows-sheet-timing/correlate.py /path/to/artifact
```

The JSON joins original renderer interval clocks, host phase markers and raw PresentMon submissions for the identified swap chain. Per-phase distributions cover the interval around observed WGC changes, or the full native phase if PTS is missing. WGC samples are `[QPC milliseconds, raw index]` and preserve repeated indices. Desktop Duplication samples add an `AccumulatedFrames` field and appear when the matching output has a validated ROI. A long gap may overlap one or more native presents. The report gives the original timing for each reader and leaves frame selection and the baseline verdict to the existing capture and comparison tools.
