# 动画基准验收

组件的静态外观见[截图索引](https://github.com/csdog/nsh-foundation-baselines/blob/main/Index.md)。动画基准记录可重复的检查点，原始录屏和时间轴保留在 Actions 附件中。[Compose Foundation 的动画验收](https://github.com/csdog/compose-foundation/blob/main/docs/shadcn-component-sop.md#动画逐帧对照)

## 采集

| 平台 | 用例 | 检查点 |
| --- | --- | --- |
| Web | Drawer 普通和减少动态效果 | 触发前、起点、中间、反向、关闭、稳定打开 |
| Web | Switch 普通和减少动态效果 | 切换前后、插值、快速反向及稳定状态 |
| Web | Carousel | 触发前、拖动中两个检查点、吸附完成 |
| Web | Sheet 入场、关闭、入场中断和减少动态效果 | 触发前、起始、中间、终点、稳定态。检查面板位移与遮罩透明度 |
| Linux、Windows | Drawer 打开与关闭、Switch 双向切换、Carousel 鼠标拖动 | 起始、进行中、稳定。Drawer 和 Switch 每个方向各取中间帧 |
| Linux、Windows | Sheet 入场、关闭 | 入场前、中间、完全展开、关闭中间和关闭后的稳定画面 |
| Android | Drawer 拖拽关闭、Carousel 滑动 | 拖动前、释放、稳定，加原始录屏和视频时间戳 |
| iOS | Drawer 拖拽关闭、Carousel 滑动 | 拖动前、按住、释放、稳定，加原始录屏和视频时间戳 |
| Android、iOS | Sheet 入场 | 打开前、中间和稳定展开，加原始录屏与所选视频帧的时间戳 |
| Android、iOS | Sheet 关闭 | 完全展开、点击关闭后的中间帧和稳定关闭，加原始录屏与所选视频帧的时间戳 |

Web 的 Drawer 使用 Playwright 可控时钟，Switch 使用浏览器过渡时间轴。
Dropdown Menu 的独立 Web 夹具可以手动复拍。在 `NSH UI baseline` 选择
`platform=web`、`mode=visual-fixture` 和 `case=dropdown-menu-default-motion`。
同一个 Web 包在两个独立 Chromium 进程里采集浅色和深色主题，记录打开及关闭的
0、25、50、75 和 100 毫秒帧，以及输入前和关闭后的原始 384×480 截图。
`compare_dropdown_motion.py` 复用 Web 的像素门槛，并在 `motion-review.json` 记录
包指纹、PNG 哈希和解码像素差异。报告状态 `review` 表示通过双轮复拍审查。
Carousel 以触点移动为输入，核对松手前的连续位移。松手后必须在 750 毫秒内吸附，
并在目标位置停留至少 50 毫秒。报告记录实测耗时。
桌面使用 Linux GTK/Xvfb 和 Windows Runner，固定浅色主题。Native Shell 驱动原生鼠标输入时，
采样器同步记录窗口。验收时查看中间帧和采样 GIF，确认 Drawer 有开关过程、Switch 滑块
有实际位移、Carousel 松手后吸附到第二张。相同起止画面、缺少中间帧或未到达目标状态均失败。

移动端使用固定模拟器和浅色主题。核对拖动前和按住实拍图，用原始录屏
检查拖动过程、遮挡、释放和稳定状态。视频呈现时间和主机输入记录是各自的
时间轴。iOS 通过实拍图定位视频里的按住阶段，Android 按输入时间窗口
检查中间画面变化。Android 还核对模拟器实际显示的画面与手势前后的实拍图。
如果系统弹窗遮挡了应用，CI 清理启动器后重试一次，原始录制上传到 `first-attempt/`。

Sheet 复用文档的 Edit profile 示例。移动端使用真实时钟，从录屏中按顺序匹配每段动画的起止画面。
每段至少有两次明显画面变化，并在 750 毫秒内进入稳定区域。关闭用例点击面板右上角的按钮，
确认面板和对话框消失。所选帧的时间戳见各用例的 `sheet-timing.csv`。
Android 入场录像通过动作检查后，选帧优先使用同时拍到面板位移和淡入的原始帧。
依据同一录像的起止画面判断姿态。面板边缘须在四条采样行中的至少三条可见。
优先选择边缘与遮罩相差至少五个亮度级的帧。找不到时再找相差至少四级的帧，仍需看到位移和淡入。
证据不足时沿用原选帧。有界补拍按独立的原始 PTS 和动作检查判定。
同时选择入场和关闭时，两段共用一次原生测试构建，各自录屏。关闭录屏在面板完全展开后启动。
移动端反向和减少动态效果仍待补齐。

Web 在原有截图采集完成后复用右侧 Sheet，分别记录点击触发器、点击遮罩后的虚拟时钟采样。
`result.json` 的 `run.sheet_measurements` 保存遮罩与面板的透明度、面板位置及首次观测到的结束时刻。
普通模式下遮罩的 150 毫秒过渡先于面板的 200 毫秒过渡完成。记录的时间含输入后的首帧与取样间隔。
减少动态效果模式下在 32 毫秒检查结束态。两种模式均断言遮罩关闭后焦点回到原触发器，并能按 Enter 重开。

桌面以完全展开时的遮罩暗度为满量程，优先取入场约 70% 和关闭约 16% 的实拍帧。
中间帧须同时显示位移和透明度变化。附件保留附近的原始采样帧，复验按遮罩暗度、
面板亮度与边缘位置选取最接近基准的实际帧，整张图的像素阈值同其他桌面用例。
Windows 若在相邻采样中分别观察到遮罩和面板变化，且间隔跨过至少两个显示帧，
可在同一任务内复拍 Sheet 一次。初次录制保存在 `first-attempt/sheet/`，复拍仍需通过全部检查。

## 复验与审核

1. 在源码仓库运行 [Animation baselines](../.github/workflows/animation-baselines.yml)。
   相关 PR 默认运行 `verify`。它固定一次基准仓库的 `main` SHA，读取对应平台的
   检查点。用 `baseline_revision` 可回放已批准的历史提交。
   默认矩阵在固定提交中有桌面基准时纳入该平台。显式验证 Linux 或 Windows 时，缺少基准会失败。
   Sheet 在各平台入库后才纳入默认矩阵。首次采集使用 `mode=review`、`component=sheet`。
   Android、iOS 的 `sheet-close` 独立入库。可用 `component=sheet-close` 单独审核，
   或用 `component=sheet,sheet-close` 在同一轮采集中审核两段动画。
2. 有意更新动画时，运行 `mode=review`，可选 `platform` 和 `component`。
   每个平台分别采集 first、repeat 两轮。核对两份报告、检查点及原生录屏。
   缺帧、尺寸不一致和超阈值都会使检查失败。失败附件包含并排差异图与差异帧 GIF。
3. Web 和桌面比对允许 RGB 任一通道差值超过 8 的像素占比至多 0.5%。
   桌面 Drawer 的开关中间帧允许通道差值超过 22 的像素占比至多 6%，
   因为一帧的时间偏差会同时改变遮罩亮度和面板边缘。
   Windows 的 Drawer 保留选中帧前后的原始中间帧，按实测面板位置和遮罩亮度与基准配对。
   在面板位移差不超过面板宽度的 25%、遮罩灰度差不超过 32 时，
   对齐两帧可见的面板区域。以投递选项的竖直边框为基准，将两帧对齐到共同的亚像素位置，
   总校正量至多 1 像素。再做 0.75 像素半径的平滑后比对，以容纳分数像素位移造成的
   DirectWrite 字体抗锯齿差异。起止状态仍直接比较整张图。
   移动端录屏检查点允许通道差值超过 22 的像素占比至多 3%，以容纳采样和抗锯齿差异。
   画面容差之外，采集脚本仍独立检查位移、连续性和结束状态。修改阈值时记录原因，
   并保留两个独立运行的证据。

### Windows 独立 Sheet 关闭审核

在 Animation baselines 选择 `platform=windows`、`mode=review`、`component=sheet-close`，填写固定的已发布基线 `f8ae856f9215bd02ba9e4115f83e674db2ccdb0b`。两个 Windows 作业各启动一个新的原生窗口并各跑一项关闭测试。两轮使用相同镜像、工具链、浅色主题和 1028×749 客户区。每轮保留完整像素、原生 JUnit、窗口归属、DXGI 时间戳和原始检查点。采集结束后恢复显示模式。

审核依次比较完全展开、原始关闭中间帧和关闭稳定态。关闭中间帧使用原有位移和透明度规则，审核只读该规则选出的帧。近似姿态和失败样本仍保留在原始附件中。只有两轮完整证据和三个全图比较都通过，审核才通过，阈值仍为 RGB 任一通道差值超过 8 的像素占比至多 0.5%。入场原始观察单独留存，入场验收仍按完整 Sheet 用例进行。现存的文档页关闭基准继续使用固定 SHA 的 `mode=verify`。

### Windows 独立 Sheet 关闭复验

先合入源码的复验支持，再合入基准仓库中的 `animations/windows/sheet-close/fixture.json` 和对应完整原始帧。基准合入后，从源码 `main` 手动运行 `platform=windows`、`mode=verify`、`component=sheet-close`，指定新基准的完整发布 SHA。

复验确认基准提交已进入基准仓库的 `main`，并核对夹具、窗口规格、审核来源及三个原始帧的哈希。它用一个新窗口重拍首轮关闭，比较选帧器采用的原始展开、关闭中间帧和稳定帧。没有清单的历史基准沿用旧文档页 WGC 验证。清单存在时，格式、来源或帧哈希有误即停止复验。完整 Sheet 的入场检查继续独立运行。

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
