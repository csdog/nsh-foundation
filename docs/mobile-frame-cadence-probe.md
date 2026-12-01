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
