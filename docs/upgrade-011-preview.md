# Context Menu Preview 升级验收

对照 NSH 0.10.0 与 0.11.1，沿用 [Meeting notes 示例](../apps/docs/src/examples/context_menu_examples/preview_rust.rs)，交互和样式不变。

## 形变与背景模糊

[Preview](../crates/components/src/context_menu/context_menu_preview.rs) 在同一 Overlay 内测量 Trigger 和预览卡片的位置。原 Trigger 保留用于还原焦点，打开期间透明。预览卡片和菜单通过各自的弹簧动画从 Trigger 展开，开场时同步淡入半径固定为 6 px 的模糊背景。启用减少动态效果后直接显示目标状态并关闭模糊。

NSH 0.11.1 的 [SharedResize::Layout](https://docs.rs/nsh-core/0.11.1/nsh_core/enum.SharedResize.html) 负责已配对的共享元素内部布局。共享动画要求在一次提交中释放源视图并挂载目标视图。这里源视图保持挂载，继续使用现有动画。iOS 的默认简单菜单仍由 UIKit 呈现，[自定义预览](../crates/components/src/context_menu.rs) 走上述应用内路径。

## Web

Linux Chromium 156.0.8078.79。桌面 1280×900 使用右键与 Escape，触屏模拟 390×844 使用长按与点击背景。每版先预热一轮，按 AB、BA 交替测量 6 轮。桌面另开一次浏览器进程，调换两个版本的初始顺序，追加 12 轮。下表汇总桌面 18 轮、触屏模拟 6 轮，保留每轮数据，未将预热计入结果。计时期间关闭录屏。打开从首个非透明卡片帧算到 300 ms 菜单动画结束，关闭从可见卡片算到卸载。统计所有采样区间的 requestAnimationFrame 回调间隔，FPS 为间隔数除以总时长，无法据此判断 GPU 实际送显帧率。

| 视口 | 阶段 | NSH | 采样间隔数 | FPS | p50 ms | p95 ms | 超过 25 ms |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: |
| 1280×900 | 打开 | 0.10.0 | 168 | 27.70 | 33.3 | 66.7 | 75.6% |
| 1280×900 | 打开 | 0.11.1 | 158 | 27.32 | 33.3 | 66.7 | 79.8% |
| 1280×900 | 关闭 | 0.10.0 | 134 | 30.12 | 33.3 | 50.0 | 77.6% |
| 1280×900 | 关闭 | 0.11.1 | 135 | 29.78 | 33.3 | 50.1 | 63.7% |
| 390×844 | 打开 | 0.10.0 | 108 | 60.00 | 16.7 | 16.7 | 0.0% |
| 390×844 | 打开 | 0.11.1 | 108 | 60.00 | 16.7 | 16.8 | 0.0% |
| 390×844 | 关闭 | 0.10.0 | 96 | 57.02 | 16.7 | 16.8 | 3.1% |
| 390×844 | 关闭 | 0.11.1 | 91 | 56.30 | 16.7 | 16.8 | 3.3% |

首批 6 轮桌面关闭从 32.48 降到 26.25 FPS，p95 从 50.0 增至 116.7 ms。交换版本顺序后追加的 12 轮分别是 29.01 和 31.71 FPS，p95 均为 50.1 ms。两批的变化方向不同。两版桌面仍有明显长帧，升级没有解决这一问题。两次浏览器进程各自的首次打开分别为 27.01 对 22.11、31.58 对 18.95 FPS，0.11.1 均偏低，只有两个首次样本，需单独复查。

[Web 行为检查](../scripts/ui-baseline/context_menu_preview.py)在完整 0.11.1 包上一次通过。覆盖右键、长按、滑动选择、键盘、关闭中途重开、关闭还原、减少动态效果和普通菜单的指针定位。桌面与触屏各测四条边及四角，小屏与横屏各测两个对角，共 20 组。两版 Trigger、卡片和菜单的稳定位置及尺寸最大差异小于 0.001 CSS px。

构建期间并行运行浏览器时，两版均出现采样间隔超过一次动画时长的情况。旧版的角落关闭帧在复测时仍出现偏差，最后采到的卡片宽度 183.41 px，触发器宽 176 px，超过 3 px 门槛。旧版的逐帧检查没有全部通过。保留原验收阈值，关闭采样开始后停止旧的打开采样，避免同时读取两组 DOM 布局。

0.11.1 的行为检查使用第一次完整构建。后续 Create 改动后，Context Menu 路由 HTML 仅更新 WebDesigner 模块的哈希，主 Wasm 和 Context Menu 相关分包逐字节相同。上表计时与录屏均使用第二次完整构建。

## 复现 Web 对照

分别将两个版本构建到独立目录，将 `BEFORE` 和 `AFTER` 设为各自包含 `index.html` 的站点目录。安装 [测试依赖](../scripts/ui-baseline/requirements.txt)，在没有其他编译和录屏任务争用 CPU 时运行。

```bash
for version in BEFORE AFTER; do
  python3 scripts/ui-baseline/context_menu_preview.py \
    --site "${!version}" --chromium /usr/bin/chromium --edges \
    --output "preview-${version}.json"
done
python3 scripts/ui-baseline/context_menu_preview_perf.py \
  --before "$BEFORE" --after "$AFTER" --chromium /usr/bin/chromium \
  --trials 6 --out preview-perf.json
python3 scripts/ui-baseline/context_menu_preview_perf.py \
  --before "$AFTER" --after "$BEFORE" --chromium /usr/bin/chromium \
  --desktop-only --trials 12 --out preview-reversed.json
```

第二次运行的 `before` 是 0.11.1，对应首次运行的 `after`。每组的 `first_cycle` 单独记录首次开启与关闭。合并时将同一版本同一阶段的 `samples` 拼接后调用脚本里的 `summarize`。
