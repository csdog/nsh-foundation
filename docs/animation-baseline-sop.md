# 动画基准验收

组件的静态外观见[截图索引](https://github.com/csdog/nsh-foundation-baselines/blob/main/Index.md)。动画基准记录可重复的检查点，原始录屏和时间轴保留在 Actions 附件中。[Compose Foundation 的动画验收](https://github.com/csdog/compose-foundation/blob/main/docs/shadcn-component-sop.md#动画逐帧对照)

## 采集

| 平台 | 用例 | 检查点 |
| --- | --- | --- |
| Web | Drawer 普通和减少动态效果 | 触发前、起点、中间、反向、关闭、稳定打开 |
| Web | Switch 普通和减少动态效果 | 切换前后、插值、快速反向及稳定状态 |
| Web | Carousel | 触发前、拖动中两个检查点、吸附完成 |
| Android | Drawer 拖拽关闭、Carousel 滑动 | 拖动前、释放、稳定，加原始录屏和视频时间戳 |
| iOS | Drawer 拖拽关闭、Carousel 滑动 | 拖动前、按住、释放、稳定，加原始录屏和视频时间戳 |

Web 的 Drawer 使用 Playwright 可控时钟，Switch 使用浏览器过渡时间轴。
Carousel 以触点移动为输入，核对松手前的连续位移。松手后必须在 750 毫秒内吸附，
并在目标位置停留至少 50 毫秒。报告记录实测耗时。
原生端使用固定模拟器和浅色主题。核对拖动前和按住实拍图，用原始录屏
检查拖动过程、遮挡、释放和稳定状态。视频呈现时间和主机输入记录是各自的
时间轴。iOS 通过实拍图定位视频里的按住阶段，Android 按输入时间窗口
检查中间画面变化。Android 还核对模拟器实际显示的画面与手势前后的实拍图。
如果系统弹窗遮挡了应用，CI 清理启动器后重试一次，原始录制上传到 `first-attempt/`。

## 复验与审核

1. 在源码仓库运行 [Animation baselines](../.github/workflows/animation-baselines.yml)。
   相关 PR 默认运行 `verify`。它固定一次基准仓库的 `main` SHA，读取对应平台的
   检查点。用 `baseline_revision` 可回放已批准的历史提交。
2. 有意更新动画时，运行 `mode=review`，可选 `platform` 和 `component`。
   每个平台分别采集 first、repeat 两轮。核对两份报告、检查点及原生录屏。
   缺帧、尺寸不一致和超阈值都会使检查失败。失败附件包含并排差异图与差异帧 GIF。
3. Web 比对允许 RGB 任一通道差值超过 8 的像素占比至多 0.5%。
   原生录屏检查点允许通道差值超过 22 的像素占比至多 3%，以容纳采样和抗锯齿差异。
   画面容差之外，采集脚本仍独立检查位移、连续性和结束状态。修改阈值时记录原因，
   并保留两个独立运行的证据。

## 发布

候选帧通过后，在源码 PR 上加 `publish:<component>`，或用
`publish:<platform>:<component>` 限定平台。合入源码 `main` 后，动画工作流会
从合入提交重拍两次，并为通过的帧创建基准更新 PR。也可从源码 `main`
手动运行 `mode=publish`。静态截图和动画使用各自的发布任务。

帧保存在 `animations/<platform>/<case>/<phase>.png`，用例索引记录来源提交
与审核链接。基准更新遵循目标仓库的分支保护。发布凭据
`NSH_BASELINES_WRITE_TOKEN` 配置在源码仓库，需要对基准仓库有
**Contents** 和 **Pull requests** 写权限。采集和复验直接读取公开基准。

本地复用相同的截图索引生成和检查点比较命令。

```sh
python scripts/ui-baseline/index.py ../nsh-foundation-baselines
python scripts/ui-baseline/animation.py compare --platform web \
  --reference ../nsh-foundation-baselines/animations/web \
  --candidate target/ui-motion/web --output target/ui-motion/comparison
```
