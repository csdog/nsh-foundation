# Android Sheet close renderer evidence

For the existing manual Android `motion` / `sheet-close` diagnostic, enable `sheet_close_timeline`, `sheet_close_frame_path` and `sheet_close_renderer_trace`. The capture keeps the same native test and original screen recording. With the extra provider available, the same trace collects app-scoped gfx/view ftrace in a separate 8 MiB ring. The attempt contains the exact requested config and raw provider listing beside the original MP4, FrameTimeline, buffer events and device recording timestamps. If `linux.ftrace` is unavailable, the original timeline and capture still run with the existing settings.

For offline analysis, select the original video frames immediately before and after the suspected gap from the attempt's `screenrecord-clock.csv`. Use its untouched `sheet-close` directory.

```bash
python scripts/ui-baseline/android_sheet_close_present.py "$capture" \
  --trace-processor "$processor" --frame-path --renderer-trace \
  --after-frame "$first" --before-frame "$last"
```

The renderer report requires the embedded app gfx/view configuration and one process corresponding to the independently matched Sheet layer. It keeps separate main-thread frame callbacks, main-thread draw synchronization, and HWUI RenderThread draw slices. It reports which original intervals overlap the video gap. Missing app/thread signals or reported ftrace loss leave the renderer evidence unavailable. Even with positive sentinels, these durations do not establish a draw-to-display match without the original buffer and FrameTimeline evidence. Only the existing video pose and pixel gate determine baseline eligibility.
