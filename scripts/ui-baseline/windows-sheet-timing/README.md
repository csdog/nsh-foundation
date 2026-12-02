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

## One-cycle Windows scheduler diagnostic

On this diagnostic ref only, dispatch Windows motion for case `sheet` with
`sheet_desktop_stream=true`, `sheet_held_desktop=true`,
`sheet_renderer_timing=true` and `sheet_scheduler=true`. To use the
previous command locally, add `--sheet-scheduler`. Keep the ordinary
Windows visual or publishing jobs on their existing routes.

Before building the test app, the scheduling preflight checks the system WPR
binary and administrator status, then starts the same kernel profile in a
separate named WPR instance. It records for two seconds and must save a
nonempty temporary ETL. The preflight deletes that ETL and retains command
logs and its result in `sheet/scheduler-preflight/`. An unavailable prerequisite
leaves the diagnostic unverified before the NSH build.
The single trial uses the original 800 ms fixture. The memory-mode WPR
instance starts after WGC verifies the before checkpoint and before the app
gets its acknowledgement. Stop it after the settled checkpoint. A complete
cycle must be observed within 20 seconds. If the host exceeds this
observation limit, it records the evidence as unverified. Stopping, exporting
and cleaning up WPR can continue after the observation limit. All WPR
commands that manage the recording use that run's unique instance. The profile allocates 32 MiB
of event buffers. Command logs, named collector status and any retained ETL
are in `sheet/presentmon-trials/800ms/sheet/`.

`sheet/renderer-timing/report.json` cross-checks the original renderer
thread-local TID with live WGC HWND owners at both ends, then binds the
scheduler timestamps to the same QPC phase receipts. Use Windows
Performance Analyzer's CPU Usage (Precise) view on the retained ETL to
verify process/thread lifetimes, the target UI TID, collector loss and
trace coverage. Align the exact matched PresentMon/native QPC interval.
A Ready interval establishes that the guest thread waited for CPU. A
Waiting interval needs a corresponding blocking stack to identify a
specific DXGI or DWM wait. Inspect Running intervals and their stacks
before drawing a CPU conclusion. VM scheduling outside the guest and
actual scanout are outside this trace. Missing timing, scheduler rows,
stacks or evidence of loss-free coverage leave the cause unverified.

The WPR result is diagnostic and does not change the original WGC,
native, pose or pixel outcomes. The two-trial offline correlator above
still expects the original two-trial artifact.


### Read a scheduler ZIP offline

Pass the intact Actions artifact ZIP directly to the offline audit. It reads
the scheduler ETL and its native receipts in memory and writes JSON to stdout.
It does not invoke WPR or extract files. Put the ZIP and optional Python
dependencies in `/dev/shm` on Linux if disk space is limited.

```bash
audit_deps=$(mktemp -d /dev/shm/nsh-sheet-etl.XXXXXX)
TMPDIR=/dev/shm python3 -m pip install --no-cache-dir --target "$audit_deps" 'dissect.etl==3.14'
PYTHONPATH="$audit_deps" python3 -B scripts/ui-baseline/windows-sheet-timing/audit_scheduler_etl.py /dev/shm/windows-motion-report.zip
```

The audit decodes the recorded CSwitch and ReadyThread layouts for this
one-cycle diagnostic. It checks the window and native thread receipts, ETL
QPC frequency, loss counters and thread ownership. It reports the target
thread's Running, Ready and Waiting intervals during the longest opening
Present. It confirms a stack module when the address is covered by an
observed load in the matching process at the stack timestamp. Rundown,
later unloads without a matching load, and ambiguous mappings produce
`candidate:` labels. An unmatched address remains hexadecimal.

In the [validated run](https://github.com/csdog/nsh-foundation/actions/runs/46919620367/artifacts/15628734583),
WPR reported zero lost events and the ETL header reported zero lost events
and buffers. The 75.268 ms Present contained 74.9058 ms Waiting, 0.0284 ms
Ready and 0.3338 ms Running. Later unload records for the same PID yield
`d3d10warp.dll`, `d3d11.dll`, and `dxgi.dll` as module candidates. The
trace confirms the application thread was waiting inside Present. These
candidate names cannot establish the exact function, synchronization
object, or scanout timing. The original visual gate determines the verdict.

## No-app-build DWM phase preflight

On the diagnostic ref, manually dispatch `ui-baseline.yml` with
`platform=windows`, `mode=motion`, `case=sheet`, and
`device=dwm-vblank-preflight`. Leave other Sheet diagnostic inputs off.
The single Windows job builds the two existing probes and opens a plain
Win32 witness window on the runner's one monitor. It runs the existing
alternating DXGI color control and Desktop Duplication observer.
Native Shell and the Sheet are outside this probe.

`target/ui-motion/windows/vblank-preflight/` retains the checked-out SHA,
raw DWM QPC queries, native control calls, and Desktop Duplication pixels
and timestamps. A successful preflight requires eight observed alternating
color states, an advancing DWM clock with stable period, and a maximum
phase residual of one quarter refresh between real desktop output and
the DWM vblank lattice. A passing preflight supports testing input at
phase fractions 1/4 and 3/4 in a later native run. A failure marks
phase feasibility unverified. The Sheet pixel gate remains 0.5%.

Use `device=dxgi-vblank-preflight` for an independent test of
`IDXGIOutput::WaitForVBlank`. The same control and ROI pixels are
recorded. The wait child verifies the same HWND, output geometry,
adapter LUID and QPC frequency as Desktop Duplication. The active
display mode supplies the nominal period. At least eight real color
states must fall within one quarter refresh of observed wait returns,
with no fitted phase offset, immediate-return or missing-refresh waits.
The child is bounded by 256 calls and four seconds, and the harness
can terminate a blocked call. The raw wait logs and result are under
`target/ui-motion/windows/wait-vblank-preflight/`.

### Held output dry calibration

On an interactive Windows desktop, reuse the two existing probe executables
to compare the current one-period wake rule with one isolated two-period wake.
The probe holds the same 1440 × 900, 64 Hz, 96 DPI output and 1028 × 749 client
as the Sheet trial. It restores the original display mode before scoring.

```powershell
python -B scripts/ui-baseline/windows_vblank_preflight.py --sheet-calibration `
  --source-sha (git rev-parse HEAD) `
  --wgc-probe target/wgc-sheet-probe/wgc-sheet-probe.exe `
  --desktop-probe target/wgc-sheet-probe/nsh-desktop-duplication-smoke.exe `
  --output target/ui-motion/windows/held-phase-calibration
```

The two policies use the same original arm timestamp and select the first
qualifying raw wake. A two-period gap must immediately follow a healthy
one-period gap. The report retains the observed wake age, actual dry
callback QPC, rejects a superseded wake, and requires one real
Desktop Duplication color within a quarter-period of the selected wait
return. The existing 20 ms guard, 20 ms acquisition limit, and 5 ms poll
gap limit also apply. An absent or late result stays unverified.

Replay with `python -B scripts/ui-baseline/windows_phase_calibration.py ROOT
--desktop ROOT/desktop-output-ID`. For the old Sheet artifact, use its
`800ms/sheet` trial as ROOT and pass `--sheet-phase-native` with the original
`phase-native.json`. Historical archives retain their color and cadence
diagnostics and cannot satisfy the live arm and callback requirements.

The callback runs on the Win32 witness message thread and records feasibility
only. The Sheet's own semantic Press, independent WGC and Desktop Duplication
first frame, and full-client 0.5% comparison remain separate requirements.

### Desktop Duplication readback preflight

Dispatch `platform=windows`, `mode=motion`, `case=sheet` and
`device=dxgi-staging-preflight` on
`baseline-windows-sheet-dd-staging-ring`. Keep the other diagnostic flags
off. One probe build runs measured blocking readback and deferred readback
on the same held 64 Hz output. Each profile keeps the original window
layout and restoration receipts, all Desktop Duplication polls and RGB
samples, and the original waiter and arm receipts. The disjoint Present
control uses 16 indexed RGB values inside the existing alternating palette
to detect loss and wrong buffer ownership.

In the deferred profile, a successful acquisition queues copies into one of
four private staging slots, submits the copies under the duplication lease,
and releases the source frame. The observer later maps only the privately
owned slot, without waiting, and preserves acquisition order in its logs.
A full or undrained ring fails the capture. The timing log records the
original QPC around copy, submit, release and mapping. The result requires
all 16 indexed colors in both profiles, the existing poll-coverage limits
for deferred acquisition, and a shorter median deferred lease. This result
measures coverage only. Keep the original phase replay separate from the
readback result, and keep the native Press and 0.5% full-client gate for Sheet.

### Deferred readback with live readiness

Dispatch the same Windows Sheet motion case on
`baseline-windows-sheet-prearm-calibration` with
`device=dxgi-prearm-calibration`. One native probe build runs only the
deferred observer with all 16 indexed colors. The no-app witness waits
through the original 60 ms warmup, then spends at most eight periods
observing the first healthy one-period wake. It records the actual later
QPC arm when the same wake is still latest and within one eighth period
of the arm. Expiry or a stale wake leaves a single rejected readiness receipt.

The original four-period window begins at that recorded arm. The main
dry cell still considers only 1P candidates and the same half-period
callback window and independent Desktop Duplication proof. An optional
`isolated-2p-only` dry cell uses the same arm with its own first qualifying
wake. It accepts a 2P wake only if it immediately follows a healthy 1P wake.
Neither cell re-arms. Replay with `windows_phase_calibration.py --prearm`
to check the original readiness and callback receipts, including the
20 ms guarded Desktop Duplication limits. This diagnostic requires loss-free
indexed capture and an independently witnessed 1P dry callback. Sheet,
the native Press, and the 0.5% complete-client gate remain separate.

### Native close receipt

Add `--sheet-press-receipt` to the existing held runner command to observe the
stock Windows test driver's close input. The opt-in path logs QPC around the
native left-button Down and Up and around dispatch of the `sheet-corner-close`
Press during that Up. Its existing renderer trace binds all three to the
accepted WGC HWND, PID and QPC frequency. The report requires one causal
receipt after the 800 ms open hold and at least 60 ms between Down and Up.
The receipt does not establish DXGI wake delivery, frame phase, or independent
desktop-output coverage. The capture and comparison rules are unchanged.

Add `--owned-native-deadline SECONDS` to bound the entire native test command,
including its cold build, on the held desktop. It assigns a waiting trampoline
to a kill-on-close Windows Job before allowing it to launch Native Shell.
A timeout preserves capture evidence, reports the exact owned-process cleanup
in `sheet/native-deadline.json`, and exits through the existing held-desktop
restoration. This can be used independently of the native close receipt or
the scheduler trace.

### Close pointer ownership

The optional `--sheet-press-ownership` mode requires an owned native deadline.
It observes the stock mouse Down and binds the exact Sheet button node, pointer
ID and press generation to its HWND and window root. The normal hold remains
in place. A UI release callback later than 25 ms after posting, or after losing
the foreground window, cancels the original press if it still holds the mouse.
If the mouse now belongs to another press, the callback leaves it alone.
This diagnostic uses the existing input trace and has no DXGI phase schedule.

To run the portable state tests, use
`python -B scripts/ui-baseline/windows-sheet-timing/test_press_ownership.py <archive>`.

### Single close targeted from an output wake

`--sheet-phase-close --owned-native-deadline SECONDS` stages one held 800 ms
trial using the owned native input mode. It requires an accepted WGC open
checkpoint and agreement with the independent Desktop Duplication observer's
window, output geometry and QPC. The test host then finds that exact monitor
and adapter LUID and observes raw DXGI waits off the UI thread.

After the original Down hold, it considers the first healthy successful wake
within four output periods. The wake must still be latest and be received
within one eighth of one period. The owning UI callback and the actual Press
dispatch both require the same wake and a QPC within one eighth of one period
of the half-period target. A rejected or late candidate cannot rearm.

The capture seals the original native receipts, WGC frames and desktop ROI
with SHA-256 digests in `phase-evidence.json`. Exit code 2 marks a successful
capture awaiting offline verification. Keep the full Sheet artifact directory
and verify it against the source SHA used for the capture.

```sh
python -B scripts/ui-baseline/windows-sheet-timing/phase_evidence.py path/to/sheet --source FULL_SOURCE_SHA
```

The verifier replays the first healthy wake and checks that the first
chronological eligible WGC pose is also the first eligible desktop pose after
Press. The result includes the original WGC frame index, QPC association and
BGRA digest. Use that exact frame for the existing full-client 0.5% comparison
and repeat the capture in a separate job before proposing publication.
