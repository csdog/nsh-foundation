# Independent Windows Sheet desktop evidence

The protected diagnostic branch runs the standalone Sheet twice in separate, fresh native windows from one stock Windows build. The native input, 800 ms waits, original WGC stream, whole-client geometry and existing 0.5% Windows image threshold are reused. This workflow emits diagnostic artifacts only.

- Before releasing the first native checkpoint in each trial, both recorders attach to the numeric HWND and PID from the live native test Job. The DXGI desktop monitor must remain the verified primary 1440×900 output. Its foreground owner and exact visible 1028×749, 96 DPI client are checked on every poll. Only the client rectangle is retained for the transition.
- An independent 16×16 hardware Present control alternates colors outside the client and is destroyed before the native input. The desktop observer preserves the raw control samples and must independently observe at least three changes. Control creation, submissions and destruction have their own QPC receipts.
- Desktop Duplication retains original packed BGRA, its LastPresentTime, raw index, accumulation counters and acquire/release bounds. The separate WGC stream retains its native SystemRelativeTime and original frames. Three full client DD endpoints must agree with both saved WGC and native endpoints. A static before endpoint can use a same-client original sampled with the calibration patch in its disjoint rectangle. No frame is recreated from a neighboring timestamp or from the reference.
- Collection is bounded at 16 seconds and 48 distinct full-client originals per trial. It buffers original bytes in memory and writes them at stop so disk compression cannot lengthen an active animation sample. The artifact retains only the owned client and the independent calibration patch.
- Each trial's `desktop-duplication/report.json` records qualified actual poses, full WGC matches, polling gaps, and cadence. A genuine qualifying DD pose with no matching WGC original can motivate a WGC delivery investigation. When either collector is incomplete, its gap says nothing about the number of rendered frames. Even loss-free DD coverage measures composed output rather than scanout or a renderer's submissions.
- Use the two full-client streams and their source receipts for independent postprocessing. This report does not approve a baseline or relax any animation criterion.

The managed branch `baseline-windows-sheet-standalone-dd-proof` permits only a manual `windows` `motion` dispatch for case `sheet` with approved baseline `1ecd7a6e4a2a4b2ef1b7800ffbd16982b368ea0b`. The hosted capture includes `dispatch.txt`, `capture-plan.json`, and the trials under `first/sheet-close` and `repeat/sheet-close`. Session, source, candidate pin, artifact SHA and both independent owners should be independently verified before interpreting a result.

## Local Desktop Duplication only

The two-collector capture shows the OS recording indicator in Desktop Duplication while Windows Graphics Capture is active. Use the standalone DD-only mode to exercise the same two native runs without opening a WGC capture session. The helper still provides the held display and disjoint hardware calibration. It leaves privacy settings and the indicator policy untouched.

```powershell
pwsh -NoProfile -File scripts/ui-baseline/build-wgc-sheet-probe.ps1 -OwnedDesktopStream
python -B scripts/ui-baseline/wgc_sheet_close.py --probe target/wgc-sheet-probe/wgc-sheet-probe.exe --owned-desktop-probe target/wgc-sheet-probe/wgc-sheet-desktop-stream.exe --repeat --standalone-sheet --owned-desktop-only --output target/ui-motion/windows-dd-only
```

For each original native screenshot the collector pins the current full-client raw index, LastPresentTime and QPC request receipt before releasing the pending native test barrier. The final audit verifies each checkpoint byte-for-byte against the archived BGRA stream. Both original intermediate poses and all stable endpoints must meet the original Windows 0.5% pair comparison. Missing poses or divergent pairs remain unverified with their raw poll and acquisition receipts. The comparison belongs to these two independent DD captures and cannot adjudicate missed frames in a simultaneous WGC session.

### GPU copy completion

The DD-only collector enqueues the unchanged full-client copy into its own staging texture. It keeps the borrowed Desktop Duplication frame until a D3D11 event query confirms GPU completion. It then releases the DD frame and maps only its own completed staging texture. A pending copy at the bounded timeout aborts the entire capture session. A submitted copy by itself does not establish completion. [Desktop Duplication frame lifetime](https://learn.microsoft.com/en-us/windows/win32/api/dxgi1_2/nf-dxgi1_2-idxgioutputduplication-releaseframe) · [D3D11 Flush and event query](https://learn.microsoft.com/en-us/windows/win32/api/d3d11/nf-d3d11-id3d11devicecontext-flush) · [D3D11 query semantics](https://learn.microsoft.com/en-us/windows/win32/api/d3d11/ne-d3d11-d3d11_query)

Each desktop poll must have a matching `copy-timing.csv` record with its original `LastPresentTime`, raw index, accumulation count and separated acquisition, GPU completion, physical DXGI release and staging readback times. The original poll stream's `released_qpc` still denotes the end of the whole poll, including readback and owner validation. Compare those durations with the earlier hold interval before attributing the sampling gap to the CPU readback. The motion and image acceptance rules remain the same.
