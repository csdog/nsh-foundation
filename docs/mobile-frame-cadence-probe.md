# Android 录屏采样诊断

计数探针复用动画基准的 Native Shell 测试宿主和模拟器录屏器。在已启动的 Android 基准模拟器上，用一次测试构建采集普通 Sheet 和独立诊断。

```sh
python scripts/ui-baseline/native_motion.py --platform android --device emulator-5554 \
  --case sheet --cadence-probe
```

GitHub Actions 可在 Animation baselines 中指定 `platform=android`、`component=sheet` 和 `cadence_probe=true`。在审核模式下，探针只跟随首轮。已有固定基准时可用 Verify 做单轮采集。

原生长按开始显示帧计数。触发长按时，输入色块由白变黄。报告根据原始视频中的相邻白、黄帧确定输入区间，再解码区间两侧至少各 100 毫秒的计数条。通过需要原始相邻帧间隔不超过 50 毫秒，而且计数持续前进。屏幕坐标来自测试宿主的布局，计数条用黑白边界和偶校验拒绝错位或遮挡。

`target/ui-motion/android/frame-cadence/` 保存原始录屏、原生布局截图、输入色块的原始 PTS 和可用的计数 CSV。采样缺失、色块不清或计数重复时，报告标记采样未验证。探针默认关闭，采集图像不参与基准比较或发布。

诊断通过说明当前录屏设置能捕捉这个独立对照的持续绘制。要确认 Sheet 是否存在或省略中间动画，Sheet 自己的录屏仍需有足够的采样覆盖。

## Sheet 合成器时序

在 Android 模拟器上将 `--frame-timeline` 与普通 Sheet 或 `sheet-close` 用例一起运行。该选项可与 `--cadence-probe` 同用。先用 `adb -s emulator-5554 shell perfetto --query` 检查 `android.surfaceflinger.frametimeline` 是否可用。

```sh
python scripts/ui-baseline/native_motion.py --platform android --device emulator-5554 \
  --case sheet --cadence-probe --frame-timeline
```

Sheet 录屏开始时，伴随进程同时启动 12 秒的 FrameTimeline 采集。对应的用例目录保留原始 `gesture.mp4`、`frame-timeline.pftrace`、Perfetto 日志和 `screenrecord-clock.csv`。时钟表从 MP4 的 Winscope v2 数据读取每张原始帧的 Android 启动时钟，并逐帧与 `ffprobe` 的 PTS 核对。采集和时钟缺失会在报告中显示为未验证。该选项不参与 Sheet 的功能断言、图像比对或基准发布。

用本地 Perfetto Trace Processor 检查对应的宿主进程和窗口图层。先导出实际帧时间线：

```sh
trace_processor query frame-timeline.pftrace \
  'SELECT p.name, f.layer_name, f.surface_frame_token, f.display_frame_token, f.ts, f.dur, f.present_type, f.jank_type FROM actual_frame_timeline_slice f LEFT JOIN process p USING (upid) ORDER BY f.ts' \
  > frame-timeline.csv
```

以 `display_frame_token` 关联 NSH 图层和 SurfaceFlinger 的实际显示帧。SurfaceFlinger 的 `ts + dur` 表示显示帧的呈现时刻，NSH 进程的同一字段表示应用提交阶段。检查视频相邻帧的 `boot_time_ns` 区间内有没有 NSH 图层已呈现的显示帧。录屏时间有缺口且期间存在呈现帧时，再排查录屏或编码链路。图层、时钟或区间覆盖不明确时保持未验证。FrameTimeline 提供时序，视觉姿态仍以录屏像素为准。

参考 [Android screenrecord Winscope v2 元数据](https://android.googlesource.com/platform/frameworks/av/+/refs/tags/android-15.0.0_r1/cmds/screenrecord/screenrecord.cpp) · [Perfetto FrameTimeline](https://perfetto.dev/docs/data-sources/frametimeline) · [Trace Processor CLI](https://perfetto.dev/docs/reference/trace-processor-cli)

### Android Sheet 开关验证分支

在专用验证分支上运行一次 Android 检查，使用同一次构建分别录制打开和关闭。此组合使用现有 `cadence_probe` 输入开启 FrameTimeline，只运行两个 Sheet 用例。

```sh
gh workflow run animation-baselines.yml --repo csdog/nsh-foundation --ref <验证分支> \
  -f mode=verify -f platform=android -f component=sheet,sheet-close -f cadence_probe=true \
  -f baseline_revision=761466efe8abead2b9ac2b1df0d51da5258453f2
```

查看采集任务的 `android-sheet,sheet-close-motion-report-first` 附件，其中 `sheet/` 和 `sheet-close/` 分别有原始录屏、时钟表和 FrameTimeline。固定基准只含打开用例，关闭的发布参考图尚未入库，因此预期比对任务会报告缺少关闭参考图。采集结果与原有像素和动画判定规则照常保留。
