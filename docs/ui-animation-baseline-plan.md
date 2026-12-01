# UI 与动画基准对齐计划

更新于 2026-12-01。覆盖 Linux、Windows、Android、iOS，以及 Web 的桌面和手机视口。对照 Compose Foundation 的用例定义、采集证据和验收流程。各平台使用自己的已审核基准，跨平台核对逻辑尺寸、布局、状态、输入行为和动画过程。 [Compose Foundation 验收 SOP](https://github.com/csdog/compose-foundation/blob/main/docs/shadcn-component-sop.md)

## 当前进度

下表统计基准仓库提交 `7f10de3` 中已发布的 PNG。截图张数记录证据规模。组件覆盖以实际列出的用例和状态为准。 [静态索引](https://github.com/csdog/nsh-foundation-baselines/blob/main/Index.md) · [动画索引](https://github.com/csdog/nsh-foundation-baselines/blob/main/animations/Index.md)

| 平台 | 静态截图 | 动画帧 | 已发布的动画场景 |
| --- | ---: | ---: | --- |
| Web | 340 | 35 | Drawer、Switch 和 Sheet 的普通与减少动态效果，Carousel 拖动与吸附，Sheet 中断 |
| Linux | 34 | 18 | Drawer、Switch、Carousel、Sheet 开关 |
| Windows | 34 | 13 | Drawer 开关、Switch 双向切换、Carousel 鼠标拖动与吸附 |
| Android | 36 | 19 | Drawer 滑动关闭、Carousel 切页与末张外滑、Switch 两种模式、Sheet 入场 |
| iOS | 36 | 18 | Drawer 滑动关闭、Carousel 切页与末张外滑、Switch 两种模式 |
| 合计 | 480 | 103 | |

- **静态基准**已覆盖 Web 组件主预览及部分交互状态。四个原生端共用八个默认场景，Android 和 iOS 各有两个额外的手势后稳定态。浅色与深色均进入静态矩阵。源码合并后，`main` 的 Web 静态检查已通过。 [静态用例配置](../scripts/ui-baseline/plan.json) · [合并后检查](https://github.com/csdog/nsh-foundation/actions/runs/46641504506)
- **动画比对**在合并前已通过 Web、Android、iOS 的 Actions 检查。Linux 的固定版本验证通过。Windows 的独立 Actions 采集在最终比对器中重放通过，旧比对器的失败记录保留。 [合并前检查](https://github.com/csdog/nsh-foundation/actions/runs/46625290241) · [Linux 复验](https://github.com/csdog/nsh-foundation/actions/runs/46606413036) · [Windows 采集与复验说明](https://github.com/csdog/nsh-foundation-baselines/pull/3)
- **五端联合复验**已通过。Web、Linux、Windows、Android 和 iOS 的采集与比对全部成功，运行固定在源码 `028bdcd` 和基准 `eed2acf`。 [五端 Actions](https://github.com/csdog/nsh-foundation/actions/runs/46654027811)

### 首批发布与待补场景

| 平台 | Button、Tabs、Popover 静态 | Sheet 动画 | Switch 与手势 |
| --- | --- | --- | --- |
| Web | 初轮 36 个场景和主题组合逐像素一致，其中 20 张已发布。另有四张 Button 按住态通过定向复拍并发布 | 10 个开关、中断及减少动态效果的检查点通过两轮比对并发布 | Drawer、Switch、Carousel 已有发布基准并通过 P0 |
| Linux | 18 张两轮逐像素一致，含定向复验的浅色和深色 Button 禁用态，已发布 | 五个开关检查点两轮差异均为 0.000%，已发布 | 鼠标拖动和首尾滚轮边界已在原生窗口验证 |
| Windows | 18 张两轮逐像素一致，已发布。Popover 两个主题均在浮层展开、键盘焦点位于触发器时采集 | WGC 两轮复拍的三个端点一致，入场通过。关闭原始帧可见，像素比对未通过 | Carousel 拖动与首尾滚轮通过。新一轮 Drawer 实拍经亚像素对齐后，开关中间帧差异分别为 0.035% 和 0.014% |
| Android | 16 张两轮逐像素一致，含定向复验的浅色和深色 Button 禁用态，已发布 | 入场基准已发布。关闭交互已通过，现有关闭录屏不足以复拍中间姿态。入场 FrameTimeline 确认本轮录屏缺口内没有应用图层呈现帧 | Switch 两种模式及 Carousel 末张外滑已发布。Carousel 嵌套通过两轮，四个检查点待后续批次入库 |
| iOS | 16 张两轮逐像素一致，含定向复验的浅色和深色 Button 禁用态，已发布 | 复拍采到有效入场中间帧。首轮入场及两轮关闭都缺有效中间帧 | Switch 两种模式和 Carousel 末张外滑通过两轮，十个检查点已发布 |

首批发布包括五端的 92 张静态截图，以及 Web、Linux、Android、iOS 的 38 张动画帧。源码固定为 `487cab9`，基准固定为 `7f10de3`。发布后各平台的静态复验和五端动画复验已启动。 [Web 静态](https://github.com/csdog/nsh-foundation/actions/runs/46711177407) · [Linux 静态](https://github.com/csdog/nsh-foundation/actions/runs/46711177999) · [Windows 静态](https://github.com/csdog/nsh-foundation/actions/runs/46711177483) · [Android 静态](https://github.com/csdog/nsh-foundation/actions/runs/46711177272) · [iOS 静态](https://github.com/csdog/nsh-foundation/actions/runs/46711178017) · [基准 PR](https://github.com/csdog/nsh-foundation-baselines/pull/4) · [五端动画复验](https://github.com/csdog/nsh-foundation/actions/runs/46711177373)

## 实施顺序

| 阶段 | 计划 | 状态与完成条件 |
| --- | --- | --- |
| P0 合并后复验 | 用源码 `main` 和基准提交 `eed2acf` 跑五端动画验证。核对每端的采集与比对结果。 | 已完成。五端采集和比对全部通过。 |
| P1 静态对齐试点 | 对照 Compose 的 Button、Tabs、Popover，补齐五端可比较的浅色与深色场景。Button 先覆盖默认、按压、禁用，Tabs 覆盖默认、切换、焦点，Popover 覆盖关闭、展开、边缘定位。按平台补键盘焦点或触屏场景。 | 五端首批 92 张已发布，全部通过发布后图像比对。Linux 两项键盘断言已在含 XTEST 的分支通过，待运行器修复 PR 合并。Web Button 的按住、释放和禁用已通过实际输入验证。原生按住仍需按平台采集。Tabs 键盘焦点覆盖 Web 和桌面。 |
| P2 动画对齐试点 | 对照 Compose 的 `sheet-open`，为 NSH Sheet 建五端共同的入场用例，再补关闭、反向或中断和减少动态效果。 | Web、Linux 的 Sheet 基准和 Android 入场基准已发布。Windows WGC 两轮取得有效入场和关闭帧。入场复验通过，关闭差异 0.693%，仍超出 0.5% 门槛。Android 关闭仍需提高采样密度。iOS 仅在复拍取得有效入场中间帧，两轮关闭均缺中间帧。移动端的中断及减少动态效果仍待补。 |
| P3 补齐现有手势与状态 | 为 Android、iOS 补 Switch 双向切换与减少动态效果。为 Drawer 和 Carousel 补取消、边界与嵌套滚动。桌面验证鼠标拖动和滚轮到边界，移动端验证触屏按住、释放和吸附。 | Web Carousel 已实测触摸取消，Linux 和 Windows 的首尾滚轮通过。Android 和 iOS 的 Switch 两种模式和 Carousel 末张外滑均通过两轮。Android 纵向嵌套轮播四张检查点通过两次独立实拍。iOS 外层手势调整后首轮通过，内层四帧与历史证据完全一致，外层移动约 71.3 点，等待同一提交的独立复拍。Android 已用系统 trace 验证取消、正常抬手和无移动三组事件，无移动按住期间的轮播区域与前后状态逐像素一致。iOS 原生测试驱动仍缺少取消入口。 |
| P4 桌面时钟验证 | 验证 Native Shell 测试驱动能否在 Linux、Windows 暂停并单步一次性动画。 | 已验证 0.7.0 的限制。Linux 原生测试和 Windows 渲染器源码均显示应用时钟与渲染时钟分离。将来若测试驱动支持控制渲染时钟，再用两轮固定时间采样验证后迁移。 |
| P5 按组件扩展覆盖 | P1–P3 入库后，对照 Compose 用例清单，按组件记录已覆盖的变体、交互状态、主题、视口和输入方式。优先补齐已有主场景缺少的焦点、禁用和触屏状态，再补缺失组件。 | Linux 18 张、Android 12 张、Windows 17 张和 iOS 8 张，共 55 张逐像素复拍一致且通过画面审核。候选已整理，待对应源码合并后入库。Windows 浅色展开菜单的首拍和复拍相差 7 像素，正按同一源码独立采集首拍。iOS Input 已确认键盘自动大写，待真实硬件首键复验。每批提交两轮报告、已批准文件和基准 SHA。 |

P5 的首批组件已有 Web 静态基准。先核对已有 Web 场景，再补原生用例。桌面保留键盘焦点和关闭后的焦点恢复，手机保留触屏操作后的稳定态。在各平台分别审核浅色和深色。下列 Compose 用例固定到 `d1b1a2c`。 [NSH 平台静态索引](https://github.com/csdog/nsh-foundation-baselines/blob/main/Index.md)

| 批次 | 静态对齐范围 | 动画与交互验收 |
| --- | --- | --- |
| Dialog、Dropdown Menu | Dialog 展开和关闭按钮聚焦。菜单展开、禁用项及视口边缘定位。 [Compose Dialog](https://github.com/csdog/compose-foundation/blob/d1b1a2c/shadcn/shared/src/jvmTest/kotlin/com/toutiaoyan/compose/ui/components/dialog/DialogScreenshotTest.kt) · [Compose Dropdown Menu](https://github.com/csdog/compose-foundation/blob/d1b1a2c/shadcn/shared/src/jvmTest/kotlin/com/toutiaoyan/compose/ui/components/dropdownmenu/DropdownMenuScreenshotTest.kt) | 断言关闭后的焦点恢复。菜单开关和子菜单切换保留交互断言，普通动画先证明有可复拍的中间姿态。 |
| Select | 占位、选中值、触发器聚焦、选中项对齐。 [Compose Select](https://github.com/csdog/compose-foundation/blob/d1b1a2c/shadcn/shared/src/jvmTest/kotlin/com/toutiaoyan/compose/ui/components/select/SelectScreenshotTest.kt) | 断言选择后的值和收起状态，再核对展开和收起过程。 |
| Checkbox、Input | Checkbox 勾选、未选、禁用和焦点。Input 空值、输入后、禁用、错误和焦点。共用表单预览检查窄视口。 [Compose Android 表单预览](https://github.com/csdog/compose-foundation/blob/d1b1a2c/shadcn/androidApp/src/screenshotTest/kotlin/com/toutiaoyan/compose/ui/screenshots/FoundationPreviewTests.kt) | 断言触屏和键盘输入能触发预期状态，并验证禁用态。实际存在可见过渡的状态再纳入动画采集。 |

原生首批候选用例为 `dialog-open`、`dropdown-menu-open`，以及仅桌面的 `dialog-close-focused`、`dropdown-menu-edge`。Dialog 核对表单初始值及关闭结果，Dropdown Menu 核对禁用项和子菜单选择结果。桌面用关闭后按 Enter 重新打开的结果验证焦点回到触发器，边缘菜单同时断言翻转与视口内定位。每个桌面平台每轮八张，每个移动平台每轮四张。先按平台用同一批用例做两轮采集，待逐像素复验通过后入库。

原生第二批计划把 Checkbox、Input 和 Select 放入同一平台构建。四个原生平台的公共用例补 `checkbox-checked`、`input-value`、`input-error`、`select-selected`，每主题核对选中状态、输入值、验证提示和菜单收起后的值。桌面另补 `select-aligned`，核对选中项与触发器重叠，以及关闭对齐时菜单位于触发器下方。Input 焦点截图等光标可稳定复拍后再加。

移动端 Sheet 的中途反向和减少动态效果都需要先验证采样密度。Android 的入场实录在 200 毫秒的面板过渡附近出现过 338 和 409.1 毫秒的相邻帧间隔。另一次从关闭参考到首个中间姿态共 488 毫秒，跨两段原始间隔。下一批应在相同录屏设置下先用普通动画验证能捕捉中间帧。反向场景由应用中途关闭真实 Sheet，再逐帧检查面板入场、转向和退回。原始帧时间戳有覆盖缺口时，记录为待验证。 [Android 原始录屏](https://github.com/csdog/nsh-foundation/actions/runs/46661798962)

已在独立分支验证采样检查原型。合成 H.264 录屏覆盖了真实缺帧、补帧重复画面和计数错误。Native Shell 0.7 的真实时钟无界面测试确认计数器会更新并按时停止。模拟器试点须确认计数器在原生弹层前后均可见，并在普通 Sheet 录屏中采到中间帧，再启用减少动态效果和反向用例。

Android 先把计数探针作为可选控制用例，与 Sheet 共用一次构建和同一 `screenrecord`。用原始录屏中的输入标记和计数条检测采样密度。控制用例即使通过，Sheet 自身仍须有合格帧覆盖，才能判断是否存在过渡。

Android 控制录屏的 MP4 保留了 Winscope v2 的设备启动时钟。已从真实控制片段读出 19 个时间戳，与 FFprobe 视频 PTS 对齐后最大相差 5 微秒，复核输入段间隔为 57.782 毫秒。下一轮在同一次构建中同步保存 Sheet 和控制录屏、采集 SurfaceFlinger FrameTimeline，并按设备时钟对齐。若显示层在录屏缺口中仍提交了有效帧，可进一步定位录屏遗漏。若两个来源都没有有效帧，保留原始证据并记录渲染侧待查。保持动画时长和像素门槛。 [Screenrecord 时间戳](https://android.googlesource.com/platform/frameworks/av/+/refs/tags/android-15.0.0_r1/cmds/screenrecord/screenrecord.cpp) · [FrameTimeline](https://perfetto.dev/docs/data-sources/frametimeline)

Windows Sheet 定向复验记录了每次 `PrintWindow` 的开始时间、结束时间和画面重复情况。入场关键处一次调用约 110 毫秒，两次相邻采样相隔约 125 毫秒。BitBlt 的采样间隔中位数为 15.8 毫秒，实际窗口图为纯白，未通过端点校验。下一步验证 Windows Graphics Capture 能否直接读取合成帧，并按相同阈值核对端点和帧间隔。两轮都采到可配对的姿态后再审核入库。 [PrintWindow 采帧附件](https://github.com/csdog/nsh-foundation/actions/runs/46681413623/artifacts/15509407420) · [BitBlt 采帧附件](https://github.com/csdog/nsh-foundation/actions/runs/46689992937/artifacts/15514665313)

WGC 已通过三个原尺寸端点核对。同一窗口和采集会话覆盖入场与关闭，按端点序号分段保存合成器 PTS 和宿主读取时间，再将实际帧交给现有 Sheet 选帧器。每轮继续保留重复帧的时间戳，丢帧和采样超限均记录为未验证。端点缺失或超阈值时暂缓批准该批次。

Windows 连续采集已由 `FrameArrived` 触发。等待 5 毫秒是超时上限，现有两次关闭在关键处的帧间隔约 47–63 毫秒，GPU 读回约 1–3 毫秒。一次构建验证了 800、808、816、824 毫秒四种关闭前等待。各次的原生断言和关闭选帧通过，12 个端点逐像素一致，关闭帧最佳差异为 0.743%，超过 0.5% 门槛。后续先确认渲染提交和 WGC 交付的时间密度，再按固定配置独立复拍。 [四轮原始证据](https://github.com/csdog/nsh-foundation/actions/runs/46723015019/artifacts/15533302005)

Windows 下一次诊断固定为同一构建的两个 800 毫秒开关周期。记录 WGC 原始帧和 PresentMon 2.3.1 的提交、丢弃与显示事件，按窗口所属进程、交换链和 QPC 时间对齐。只有 WGC 间隔里实际出现可归属的显示事件，才能确认该区间还有一次显示机会。仍需用真实像素证明是否错过了新姿态。追踪丢失、无法归属或只有事件缺席时标记为未验证。 [PresentMon 2.3.1](https://github.com/GameTechDev/PresentMon/releases/tag/v2.3.1)

Android 15 的 `input motionevent` 支持 `CANCEL`，但逐条执行会重新生成 `downTime`。Native Shell 的滚动仲裁会读取这个时间，因此采集使用一个 `UiAutomation.injectInputEvent` 会话发送连续的 `DOWN → MOVE → CANCEL`，沿用同一 `downTime`、触点和显示器，并检查每次注入结果和目标窗口收到的原始动作。复用独立 Carousel 示例验证轨道位移大于 0 且未越过半页，轮播回到首张且上一张按钮禁用。另用相同轨迹以 `UP` 结束和省略 `MOVE` 检验断言。 [Android 输入命令](https://android.googlesource.com/platform/frameworks/base/+/refs/tags/android-15.0.0_r1/services/core/java/com/android/server/input/InputShellCommand.java#613) · [系统注入](https://android.googlesource.com/platform/frameworks/base/+/refs/tags/android-15.0.0_r1/core/java/android/app/UiAutomationConnection.java#153)

固定的 Native Shell 0.7 Android 测试宿主没有目标窗口的原始事件观察接口。模拟器提供 Perfetto 的 `android.input.inputevent` 分发记录。使用独立测试 APK 注入后，核对目标窗口的 DOWN、MOVE、CANCEL 与回弹，及 UP 对照。无移动对照按住截图的整个采样区间必须在目标窗口完成 DOWN 之后、系统分发 CANCEL 之前。复拍已满足这两个时间条件，轮播区域与前后图像逐像素一致。 [窗口 trace 与实拍](https://github.com/csdog/nsh-foundation/actions/runs/46725936684/artifacts/15532873411) · [无移动对照复拍](https://github.com/csdog/nsh-foundation/actions/runs/46732179270/artifacts/15538665826)

Carousel 移动端保留 `carousel` 和 `carousel-last-edge` 的既有路径，独立保存 `carousel-nested`。内层切页时父层偏移峰值须不超过 3 点，外层滑动时父层至少移动 24 点且最终页索引保持。回放使用实际轨道画面和原始 PTS。Android 嵌套已通过两轮，iOS 改为定向验证外层拖动停留后抬手。首张外滑目前发生在录屏开始前，仅有行为断言。同一 Runner 复用冷构建时，两轮须分别启动测试宿主，并保留各自退出状态和附件。 [Android 首轮](https://github.com/csdog/nsh-foundation/actions/runs/46694557650) · [Android 复拍](https://github.com/csdog/nsh-foundation/actions/runs/46700433413) · [iOS 定向采集](https://github.com/csdog/nsh-foundation/actions/runs/46737672336)

## PR 协作和测试批次

- Codex 主会话管理源码仓库和基准仓库的全部相关 PR，接续已有 PR，记录目标分支、当前 SHA、审查和 CI 结果。主会话负责建立 PR、合并和发布。
- 子代理使用 `cursor-pr-roles` 分工，在独立工作区完成实现、验证或独立审查。交接时提供冻结的 SHA、改动范围、验证证据和未解决事项。主会话汇总 Cursor Bugbot 与 Security Review 对当前 SHA 的结论后处理发现。
- 每个组件先补齐同一批次的相关状态、主题和输入，再集中采集。优先复用已有 Runner、测试驱动、采集脚本和报告。尽量让同一平台的一次构建覆盖批次内的用例，按失败平台或组件定向复验。
- 共用采集机制、依赖同一实现的用例可进入同一个 PR。静态和动画需要独立审核，或改动有单独的风险与回滚范围时再拆分。冻结一批改动后再推送。新的 PR 提交会取消同一个 PR 上较旧的自动检查。手动采集与发布各自运行，保留独立复拍证据。

## 验收和进度更新

Linux 的原生 GTK 试验中，点击等到 1500 ms 的一次性动画结束后才返回。此时应用定时器尚未推进，随后执行 `clock.runFor(80)` 也无法得到第 80 ms 的动画帧。Windows 0.7.0 的渲染器从自身的运行时间推进动画。两端继续使用原生窗口采样。 [Native Shell 测试时钟说明](https://docs.rs/crate/nsh-testing/0.7.0/source/src/module.rs) · [Windows 渲染时钟源码](https://docs.rs/crate/nsh-platform-windows/0.7.0/source/src/surface.rs)

1. **先定用例。** 记录组件、变体、状态、平台、视口、主题及输入方式，并附固定版本的上游参考。静态截图对比相同状态。动画从同一触发事件或可见状态变化对齐，另有交互断言验证结果。
2. **采集与审核。** 固定环境和源码 SHA，保留独立的两轮采集。审核静态图的基准、实拍和差异图。动画按 SOP 核对时间轴、位移、遮罩、稳定状态及平台阈值。保存可以复查的报告和附件。
3. **入库与复验。** 将批准的截图或帧提交到基准仓库，记录基准 SHA。用新的采集对这个 SHA 复验，并在进度中标为「已复验」。记录不适用或受限平台的具体原因。

静态首拍与复拍若出现可重复的阶段差异，可用 `capture` 对同一源码、基准和用例再独立采一次首拍。用现有 `run.py` 的精确比较核对两个作业 `actual/` 下的同名文件，保留 `capture.log` 和两份报告。逐像素一致并通过画面审核后，按常规 `verify` 从全新作业核对已发布基准。

首批入库后的静态复验按平台各跑一个批次，从新基准路径反查用例，覆盖 Web 24 张、Linux 18 张、Windows 18 张、Android 16 张、iOS 16 张。校验每个选中用例的视口和主题均齐全。动画用一轮五端矩阵，固定同一基准 SHA，并按已发布帧自动选择可选用例。

每次更新进度时补一行，至少填写范围、当前状态、源码与基准 SHA、Actions 证据和缺口。可用状态为「待采集」「待审核」「已入库」「已复验」「受阻」。

| 日期 | 交付 | 当前状态 | 源码 / 基准 | 证据 |
| --- | --- | --- | --- | --- |
| 2026-12-01 | 既有 Drawer、Switch、Carousel 动画和桌面原生动画基准 | 已入库，五端已复验 | `028bdcd` / `eed2acf` | [源码 PR #1](https://github.com/csdog/nsh-foundation/pull/1) · [基准 PR #3](https://github.com/csdog/nsh-foundation-baselines/pull/3) · [五端 Actions](https://github.com/csdog/nsh-foundation/actions/runs/46654027811) |
| 2026-12-01 | 源码 `main` 的 Web 静态验证 | 已复验 | `028bdcd` / `eed2acf` | [Actions 记录](https://github.com/csdog/nsh-foundation/actions/runs/46641504506) |
| 2026-12-01 | Web 的 Button、Tabs、Popover 静态候选 | 两轮通过，待入库 | `9868ec2` / `eed2acf` | [静态采集](https://github.com/csdog/nsh-foundation/actions/runs/46657436484) |
| 2026-12-01 | Linux 的 Button、Tabs、Popover 静态候选 | 16 张通过独立两轮比对。Button 禁用态待复验 | `9868ec2` / `eed2acf` | [Linux 静态采集](https://github.com/csdog/nsh-foundation/actions/runs/46657436484/job/142677779613) |
| 2026-12-01 | Android 的 Button、Tabs、Popover 静态候选 | 14 张通过独立两轮比对。Button 禁用态待复验 | `9868ec2` / `eed2acf` | [Android 静态采集](https://github.com/csdog/nsh-foundation/actions/runs/46657436484/job/142677779567) |
| 2026-12-01 | Windows 的 Button、Tabs、Popover 静态候选 | 15 张通过独立两轮比对。Button 禁用态和浅色 Popover 展开态待复验 | `9868ec2` / `eed2acf` | [Windows 静态采集](https://github.com/csdog/nsh-foundation/actions/runs/46657436484/job/142677779675) |
| 2026-12-01 | Web、Linux 的 Sheet 动画候选 | 两轮通过，待入库 | `9868ec2` / `eed2acf` | [动画采集](https://github.com/csdog/nsh-foundation/actions/runs/46657436210) |
| 2026-12-01 | Android 的 Sheet 入场、Switch 普通和减少动态效果 | 11 个检查点两轮通过，最大差异 0.493%，待入库 | `ff8ee0b` / `eed2acf` | [Android 动画复验](https://github.com/csdog/nsh-foundation/actions/runs/46661798962) |
| 2026-12-01 | Android Button 禁用态 | 两个主题均完成两轮精确比对，待入库 | `020d4b4` / `eed2acf` | [Android 定向静态复验](https://github.com/csdog/nsh-foundation/actions/runs/46665930119) |
| 2026-12-01 | Linux Button 禁用态 | 两个主题均完成两轮精确比对，待入库 | `020d4b4` / `eed2acf` | [Linux 定向静态复验](https://github.com/csdog/nsh-foundation/actions/runs/46665929496) |
| 2026-12-01 | Windows Button 禁用态和 Popover 展开态 | 定向复验中 | `a764817` / `eed2acf` | [Windows 定向静态复验](https://github.com/csdog/nsh-foundation/actions/runs/46670027068) |
| 2026-12-01 | Android Sheet 入场与关闭合录 | 首轮漏过入场中间帧，复拍遇到模拟器掉线。独立录屏待复验 | `020d4b4` / `eed2acf` | [Android 动画复验](https://github.com/csdog/nsh-foundation/actions/runs/46665929443) |
| 2026-12-01 | Android Carousel 首张切换和末张外滑 | 首张切换基准帧差异均为 0.000%。末张定位断言超时，已改为独立候选 | `020d4b4` / `eed2acf` | [Android 轮播采集](https://github.com/csdog/nsh-foundation/actions/runs/46665861098/job/142707766327) |
| 2026-12-01 | Windows 原生 Drawer 中间帧 | 用真实实拍回放通过，入场差异为 0.027%，关闭为 0.054%。待新采集复验 | `f9844b5` 采集、`473c967` 比对 / `eed2acf` | [Windows 原始采集](https://github.com/csdog/nsh-foundation/actions/runs/46665861098/job/142707766305) |
| 2026-12-01 | Android、iOS 的 Sheet 与 Carousel 末张外滑 | 已在验证分支启动定向复验 | `be44e13` / `eed2acf` | [Android 定向复验](https://github.com/csdog/nsh-foundation/actions/runs/46671509006) · [iOS 定向复验](https://github.com/csdog/nsh-foundation/actions/runs/46671509093) |
| 2026-12-01 | Windows Sheet 入场采样 | 两次失败录屏均显示相邻帧漏过有效姿态。已启动严格门槛下的一次同任务补拍 | `9fdbfe2` / `eed2acf` | [失败采集](https://github.com/csdog/nsh-foundation/actions/runs/46665931646) · [补拍复验](https://github.com/csdog/nsh-foundation/actions/runs/46673530533) |
| 2026-12-01 | iOS 的 Button、Tabs、Popover 静态候选 | 14 张通过独立两轮比对。Button 禁用态待复验 | `9868ec2`、`d1f4cbd` / `eed2acf` | [iOS 静态采集](https://github.com/csdog/nsh-foundation/actions/runs/46657436484/job/142677779246) · [Button 禁用态复验](https://github.com/csdog/nsh-foundation/actions/runs/46675256199) |
| 2026-12-01 | Windows Button 禁用态与 Popover 展开 | 两张 Button 图逐像素一致，待入库。浅色 Popover 仍有光标差异 | `a764817` / `eed2acf` | [Windows 定向静态复验](https://github.com/csdog/nsh-foundation/actions/runs/46670027068) |
| 2026-12-01 | Windows Popover 展开、触发器键盘焦点 | 两个主题均通过两轮精确比对。浅色加入草稿，深色草稿更新至同一焦点状态 | `e139a9e` / `eed2acf` | [Windows Popover 复验](https://github.com/csdog/nsh-foundation/actions/runs/46676527980) · [基准草稿](https://github.com/csdog/nsh-foundation-baselines/pull/4) |
| 2026-12-01 | Android Sheet 关闭与 Carousel 末张外滑 | 两轮交互均通过。Carousel 两个检查点差异为 0.000%，待入库。Sheet 关闭中间帧差异为 28.629%，采样密度待提高 | `be44e13` / `eed2acf` | [Android 定向动画复验](https://github.com/csdog/nsh-foundation/actions/runs/46671509006) |
| 2026-12-01 | 源码 PR 当前提交的既有 Web、Linux、Android 动画 | Web 和 Linux 实拍通过回放比对。Android Drawer 采集成功，Carousel 进入输入前测试宿主断开 | `d1f4cbd` / `eed2acf` | [五端 PR 检查](https://github.com/csdog/nsh-foundation/actions/runs/46673990736) |
| 2026-12-01 | Android 既有 Drawer、Carousel 宿主断开诊断 | 定向复验已启动，失败时保留设备端进程与崩溃日志。活动输入断言和重试条件沿用原规则 | `e7c2b46` / `eed2acf` | [Android 定向复验](https://github.com/csdog/nsh-foundation/actions/runs/46678671706) |
| 2026-12-01 | Windows Sheet 两轮有效实拍 | 两轮各只保留一张有效入场中间帧，遮罩进度分别约为 67% 和 94%，无法配对。三个端点零差异，关闭中间帧差异为 0.225% | `9868ec2`、`9fdbfe2` / `eed2acf` | [首轮采集](https://github.com/csdog/nsh-foundation/actions/runs/46657436210) · [最新采集](https://github.com/csdog/nsh-foundation/actions/runs/46673530533) |
| 2026-12-01 | iOS Sheet、Switch 和 Carousel 末张外滑首轮 | 五段录屏均完成，Switch 与 Carousel 检查通过。Sheet 入场及关闭缺少有效中间帧，关闭转换附近的相邻帧间隔约为 1.18 秒 | `be44e13` / `eed2acf` | [iOS 定向复验](https://github.com/csdog/nsh-foundation/actions/runs/46671509093) |
| 2026-12-01 | Windows 既有动画复验 | Switch、Carousel 直接通过。Drawer 入场原差异 6.061%，根据面板边框亚像素对齐后，入场 0.035%、关闭 0.014%。人为将内部文字下移七像素时，以 19.400% 的差异失败 | `ff307ae` 采集 / `eed2acf` | [Windows 原始采集](https://github.com/csdog/nsh-foundation/actions/runs/46673990736/job/142737817801) |
| 2026-12-01 | Windows Sheet 采帧间隔诊断 | 单轮定向采集已启动，收集窗口调用耗时、采样间隔和重复画面。当前固定版本尚无 Windows Sheet 基准，该运行只用于分析采集附件 | `ffb400a` / `eed2acf` | [Windows 定向采集](https://github.com/csdog/nsh-foundation/actions/runs/46681413623) |
| 2026-12-01 | Android 原有动画的 ADB 传输 | Drawer 录屏中途丢失宿主，紧接着 Carousel 启动时 `adb reverse` 回报设备离线。事后查询时 ADB 已恢复，未触发旧重试条件。设备日志记录到 WebSocket 连接重置，未记录应用崩溃 | `e7c2b46` / `eed2acf` | [Android 测试日志](https://github.com/csdog/nsh-foundation/actions/runs/46678671706/job/142753858470) · [设备日志附件](https://github.com/csdog/nsh-foundation/actions/runs/46678671706/artifacts/15508085102) |
| 2026-12-01 | Android 已确认的 ADB 离线恢复 | 从原生 JUnit 判断运行中的传输故障。明确故障最多恢复一次，保留两次日志。一旦记录到功能断言失败或宿主崩溃，当前设备离线也不能触发重试。已用固定版本 NSH 报告和 14 个模拟工作流场景验证，待 GitHub Actions 实跑 | `12ab5c2` / `eed2acf` | [源码 PR](https://github.com/csdog/nsh-foundation/pull/2) |
| 2026-12-01 | Android 离线恢复边界 | 本地已补齐同用例随断线缺失结束帧，以及受管模拟器仍离线而无法导出日志的恢复路径。八个模拟流程与三个 JUnit 场景通过，独立复核完成。等待同一批五端检查结束后推送复审 | `6b19521` 本地 / `eed2acf` | [结束帧审查](https://github.com/csdog/nsh-foundation/pull/2#discussion_r4756938253) · [离线日志审查](https://github.com/csdog/nsh-foundation/pull/2#discussion_r4756938274) |
| 2026-12-01 | Web Button 持续按压 | 独立分支已补齐两视口、两主题的 RSX 按住截图及释放断言，增加 Rust 和 TSX Run 路径，并验证禁用态按下和释放不触发回调。浏览器探测与已有激活态比对通过，已用一次构建启动按住、禁用和激活三个用例的定向复验 | `a98b3a1` / `ff9ce6e` 基准草稿 | [Web Button 定向复验](https://github.com/csdog/nsh-foundation/actions/runs/46686517976) |
| 2026-12-01 | 当前源码 PR 的 Web 动画 | Drawer、Switch、Carousel 的 25 个检查点均与固定基准比对通过，最大像素差异为 0.086% | `3bf2540` 的合并测试提交 `be31ee0` / `eed2acf` | [Web 实拍](https://github.com/csdog/nsh-foundation/actions/runs/46684362619/job/142774311329) |
| 2026-12-01 | iOS Button 禁用态 | 浅色与深色均通过两轮逐像素比对，且实拍已确认禁用按钮可见。两张截图已加入基准草稿 | `d1f4cbd` / `eed2acf`，草稿 `33f088d` | [iOS 定向静态复验](https://github.com/csdog/nsh-foundation/actions/runs/46675256199) · [基准草稿](https://github.com/csdog/nsh-foundation-baselines/pull/4) |
| 2026-12-01 | 当前源码 PR 的 Web 静态检查 | 默认 Web 静态矩阵已通过 GitHub Actions | `3bf2540` / `eed2acf` | [Web 静态检查](https://github.com/csdog/nsh-foundation/actions/runs/46684362636) |
| 2026-12-01 | 当前源码 PR 的 Android 动画 | Drawer 和 Carousel 原生断言均首轮通过，实拍分别捕获五次与九次可见变化。六个检查点与固定基准逐像素一致。本次未触发 ADB 恢复 | `3bf2540` 的合并测试提交 `be31ee0` / `eed2acf` | [Android 实拍](https://github.com/csdog/nsh-foundation/actions/runs/46684362619/job/142774311327) |
| 2026-12-01 | 当前源码 PR 的 Linux 动画 | Drawer、Switch、Carousel 的 13 个检查点均与固定基准比对通过，最大像素差异为 0.037% | `3bf2540` 的合并测试提交 `be31ee0` / `eed2acf` | [Linux 实拍](https://github.com/csdog/nsh-foundation/actions/runs/46684362619/job/142774311219) |
| 2026-12-01 | Windows Sheet 第三轮和采帧诊断 | 三个端点和前两轮均一致。两次回放中，入场分别差 0.620% 和 69.257%，关闭分别差 5.474% 和 2.022%，均未通过 0.5% 门槛。初步定位到 `PrintWindow` 的采样间隔 | `ffb400a` / `eed2acf` | [诊断实拍与 CSV](https://github.com/csdog/nsh-foundation/actions/runs/46681413623/artifacts/15509407420) |
| 2026-12-01 | Web Button 按住态定向通过 | 两个视口和两个主题的按住态均逐像素复拍一致，已加入基准草稿。八个已有禁用和激活组合也与固定基准完全一致。原生按住和动态加载状态仍待实测 | `a98b3a1` / `ff9ce6e`，草稿 `36d598a` | [Button 实跑](https://github.com/csdog/nsh-foundation/actions/runs/46686517976) · [基准草稿](https://github.com/csdog/nsh-foundation-baselines/pull/4) |
| 2026-12-01 | Windows Sheet BitBlt 采集试验 | 启动一次定向 Windows 采集，核对原尺寸端点像素和高精度采样间隔。仅在此试验中启用，既有比较阈值照常使用 | `7005616` / `eed2acf` | [定向采集](https://github.com/csdog/nsh-foundation/actions/runs/46689992937) |
| 2026-12-01 | 当前源码 PR 的 Windows 动画 | 13 个检查点均通过。Drawer 入场与关闭中间帧差异分别为 0.705% 和 0.132%，三个端点逐像素一致 | `3bf2540` 的合并测试提交 `be31ee0` / `eed2acf` | [Windows 实拍](https://github.com/csdog/nsh-foundation/actions/runs/46684362619/job/142774311950) |
| 2026-12-01 | Dialog 与 Dropdown Menu 原生静态候选 | 四个可选用例已实现在独立分支。24 个模拟驱动流程、两项反向检查与 TSX 语法构建通过，待原生焦点、布局和两轮像素复验 | `b49b29c` 本地分支 / `36d598a` 基准草稿 | [首批用例与验收](#实施顺序) |
| 2026-12-01 | 纵向嵌套 Carousel | 独立分支已把录屏分析限定在实际滑轨，避开指标文字。合成 MP4 和 MOV 验证通过，文字变化和无效裁剪会失败。Android、iOS 的真实裁剪坐标和轨道动作待复验 | `a00035bd` 本地分支 / `eed2acf` | [移动端批次与验收](#实施顺序) |
| 2026-12-01 | 当前 PR 五端已发布动画复验 | Web、Linux、Windows、Android、iOS 的采集及比对全部通过。下一批已整理 Button 按住和 Android 审查修复，待当前提交复验 | `3bf2540` 的合并测试提交 `be31ee0` / `eed2acf` | [五端复验](https://github.com/csdog/nsh-foundation/actions/runs/46684362619) |
| 2026-12-01 | iOS Switch 与 Carousel 末张外滑复拍 | 十个检查点两轮均通过，最大差异为 0.174%，已加入草稿。第二轮 Sheet 入场捕获到有效中间帧，关闭仍缺帧，两项尚无可复拍基准 | `be44e13` / `eed2acf`，草稿 `761466e` | [iOS 定向复验](https://github.com/csdog/nsh-foundation/actions/runs/46671509093) · [基准草稿](https://github.com/csdog/nsh-foundation-baselines/pull/4) |
| 2026-12-01 | 纵向嵌套 Carousel 外层滑动 | 原生截图和录屏均须显示 Forest 锚点上移至少 24 点，且录屏时间顺序正确。反向测试和独立复审通过。已启动 Android 三用例的一次实拍以校准坐标，嵌套用例此次先验采集，首张切换与末张外滑按固定基准比对。iOS 松手帧仍待核验 | `1912e47` / `761466e` 基准草稿 | [Android 定向实拍](https://github.com/csdog/nsh-foundation/actions/runs/46694557650) |
| 2026-12-01 | Button 链接按住反馈 | 对照 Nova 链接样式后修复 1 点位移。新构建通过桌面鼠标和手机触摸断言，松开只触发一次原地址。按住、禁用和激活的 12 张截图通过固定基准比对，独立复审通过 | `9eb3c7f` / `761466e` 基准草稿 | [Cursor 复审](https://github.com/csdog/nsh-foundation/pull/2#discussion_r4757518032) · [Web 定向验证](https://github.com/csdog/nsh-foundation/actions/runs/46694887829) |
| 2026-12-01 | 新源码 PR 的 Web 验证 | 静态 Actions 通过。25 个已发布动画检查点均通过本地复核，最大像素差异为 0.073% | `8404588` 的合并测试提交 `69fc165` / `eed2acf` | [Web 静态检查](https://github.com/csdog/nsh-foundation/actions/runs/46692792150) · [Web 动画实拍](https://github.com/csdog/nsh-foundation/actions/runs/46692792196/job/142804656280) |
| 2026-12-01 | Dialog 和 Dropdown Menu 第一次原生采集 | Linux 的 Dialog 展开及 Dropdown Menu 展开两主题均通过行为断言，四张图两轮逐像素一致。Dialog 键盘关闭未完成，菜单边缘用例方向键未打开菜单。先排查两条键盘路径再分批复验 | `b49b29c` / `761466e` 基准草稿 | [Linux 定向采集](https://github.com/csdog/nsh-foundation/actions/runs/46695409628) |
| 2026-12-01 | Windows Sheet BitBlt 实测 | 原生交互测试通过。143 次抓取仅记录初始一帧变化，1028×749 的首帧完全为白色，与相同端点差异 5.420%，超过 0.5% 阈值 | `7005616` / `eed2acf` | [Windows 原始试验](https://github.com/csdog/nsh-foundation/actions/runs/46689992937) |
| 2026-12-01 | 新源码 PR 的 Linux 动画 | 13 个已发布检查点均通过本地回放，最大像素差异为 0.037% | `8404588` 的合并测试提交 `69fc165` / `eed2acf` | [Linux 实拍](https://github.com/csdog/nsh-foundation/actions/runs/46692792196/job/142804656648) |
| 2026-12-01 | Windows Sheet WGC 端点实验 | 首次 MSVC 编译缺少 WinRT Foundation 头文件，修复后已重新启动。先检查 SDK、WGC 与 D3D11，再核对真实 Sheet 的三个稳定端点，保存原始 BGRA、裁剪坐标和时间戳 | `94cf6e0` / `eed2acf` | [首次编译](https://github.com/csdog/nsh-foundation/actions/runs/46696966231) · [WGC 定向复验](https://github.com/csdog/nsh-foundation/actions/runs/46697363426) |
| 2026-12-01 | 新源码 PR 的 Windows 动画 | 13 个已发布检查点均通过本地回放。Drawer 入场和关闭差异分别为 0.427% 和 0.031%，三个端点逐像素一致 | `8404588` 的合并测试提交 `69fc165` / `eed2acf` | [Windows 实拍](https://github.com/csdog/nsh-foundation/actions/runs/46692792196/job/142804656226) |
| 2026-12-01 | 新源码 PR 的 Android 动画 | Drawer 和 Carousel 首轮通过，六个已发布检查点均逐像素一致。Web、Linux、Windows、Android 的实拍全部完成后，iOS 仍在排队 | `8404588` 的合并测试提交 `69fc165` / `eed2acf` | [Android 实拍](https://github.com/csdog/nsh-foundation/actions/runs/46692792196/job/142804656859) |
| 2026-12-01 | Android 纵向嵌套 Carousel 首轮 | 三个原生用例均通过；常规切页和末张外滑的五张检查点与固定草稿逐像素一致。嵌套录屏内外两段均有证据，外层 Forest 锚点上移 158.17 点。已启动相同提交的独立复拍 | `1912e47` / `761466e` 基准草稿 | [首次实拍](https://github.com/csdog/nsh-foundation/actions/runs/46694557650/job/142811074590) · [独立复拍](https://github.com/csdog/nsh-foundation/actions/runs/46700433413) |
| 2026-12-01 | 最新源码 PR 复审 | Cursor Bugbot、安全和审批检查均通过，所有审查线程已关闭。五端采集及 Web 静态检查仍在运行 | `a9f502e` / `eed2acf` | [源码 PR](https://github.com/csdog/nsh-foundation/pull/2) · [五端检查](https://github.com/csdog/nsh-foundation/actions/runs/46698949516) |
| 2026-12-01 | Linux 键盘用例复验 | Runner 缺少 `libxtst6`，原生测试驱动无法注入 Tab 等键盘操作。补齐依赖后，本地 Xvfb 检测到 XTEST 2.2。四个用例仍使用原有断言，已一起启动复拍 | `3292e26` / `761466e` 基准草稿 | [Linux 复验](https://github.com/csdog/nsh-foundation/actions/runs/46700608492) |
| 2026-12-01 | iOS 嵌套 Carousel 松手证据 | 候选要求松手画面匹配按住之后、内层稳定之前或同一帧的原始录屏时间戳。合成 MOV 和独立复审通过。源码 PR 的 iOS Job 开始后，定向实拍已提交 | `10a0f8c` / `761466e` 基准草稿 | [iOS 定向实拍](https://github.com/csdog/nsh-foundation/actions/runs/46704565364) |
| 2026-12-01 | 最新源码 PR 的 Web 复验 | Web 静态 Actions 通过，25 个已发布动画检查点通过回放，最大差异 0.085% | `a9f502e` 的合并测试提交 `630abbc` / `eed2acf` | [Web 静态检查](https://github.com/csdog/nsh-foundation/actions/runs/46698949182) · [Web 动画实拍](https://github.com/csdog/nsh-foundation/actions/runs/46698949516/job/142827213806) |
| 2026-12-01 | 最新源码 PR 的 Linux 动画 | Drawer、Switch、Carousel 的 13 个已发布检查点通过回放，最大差异 0.037% | `a9f502e` 的合并测试提交 `630abbc` / `eed2acf` | [Linux 实拍](https://github.com/csdog/nsh-foundation/actions/runs/46698949516/job/142827213933) |
| 2026-12-01 | 最新源码 PR 的 Android 动画 | Drawer 与 Carousel 原生断言首轮通过，实拍观察到五次和八次变化。六个检查点逐像素一致，未触发恢复 | `a9f502e` 的合并测试提交 `630abbc` / `eed2acf` | [Android 实拍](https://github.com/csdog/nsh-foundation/actions/runs/46698949516/job/142827213892) |
| 2026-12-01 | Windows Sheet WGC 端点通过 | 硬件 D3D11 捕获同一窗口，将 1030×781 原始画面按真实客户区裁成 1028×749。三张端点全 RGB 逐像素一致。下一步是用连续采集验证实际中间帧与可复拍性 | `94cf6e0` / `eed2acf` | [三端点实拍与坐标](https://github.com/csdog/nsh-foundation/actions/runs/46697363426/artifacts/15515938690) |
| 2026-12-01 | Linux Dialog 和 Dropdown Menu 两轮通过 | 加入 XTEST 后，四个用例两个主题的全部断言通过，八张截图逐像素一致。Windows 和 Android 各启动一次构建、两轮复拍，结果归入后续静态批次 | `3292e26` / `761466e` 基准草稿 | [Linux](https://github.com/csdog/nsh-foundation/actions/runs/46700608492) · [Windows](https://github.com/csdog/nsh-foundation/actions/runs/46704436196) · [Android](https://github.com/csdog/nsh-foundation/actions/runs/46704436096) |
| 2026-12-01 | Android 嵌套 Carousel 第二轮 | 录屏确认外层锚点上移 159.10 点，第二轮四个嵌套检查点与首轮逐像素一致。既有常规切页和外滑检查点也全部一致，嵌套候选留在下一批 | `1912e47` / `761466e` 基准草稿 | [Android 独立复拍](https://github.com/csdog/nsh-foundation/actions/runs/46700433413/job/142832450429) |
| 2026-12-01 | Android Sheet 录屏采样控制 | Sheet 和计数控制共用一次构建。探针以原始输入色块和计数条判定 PTS 覆盖，保留原始录屏和 CSV。探针未确认会独立报告，普通 Sheet 断言保持有效。已启动实际 Android 采集 | `400fbb5` / `761466e` 基准草稿 | [Android 采样控制](https://github.com/csdog/nsh-foundation/actions/runs/46705205364) |
| 2026-12-01 | Windows Sheet WGC 连续采集 | 独立任务开始用同一会话覆盖入场和关闭，保留原始 BGRA、合成器 PTS、重复帧时间戳和读取时间。端点、选帧与像素阈值保持原样 | `976b798` / `eed2acf` | [连续帧实拍](https://github.com/csdog/nsh-foundation/actions/runs/46705352523) |
| 2026-12-01 | Android 嵌套 Carousel 候选整理 | 四张检查点和索引已提交到本地独立基准分支。随对应源码审核后再发布，首批基准草稿保持原有范围 | `1912e47` / `775634a` 本地候选 | [Android 独立复拍](https://github.com/csdog/nsh-foundation/actions/runs/46700433413/job/142832450429) |
| 2026-12-01 | 最新源码 PR 的 Windows 动画 | Drawer、Switch、Carousel 的 13 个已发布检查点通过回放，最大差异 0.590%，三个 Drawer 端点逐像素一致 | `a9f502e` 的合并测试提交 `630abbc` / `eed2acf` | [Windows 实拍](https://github.com/csdog/nsh-foundation/actions/runs/46698949516/job/142827214076) |
| 2026-12-01 | Checkbox、Input、Select 静态候选 | Linux 和 Windows 每轮各十张，Android 和 iOS 每轮各八张。36 个模拟驱动场景及三项失败分支检查通过。真实选项选择、软键盘收起和桌面弹层对齐仍待实拍 | `4f70791` 本地源码候选 | 与当前静态批次分阶段实拍 |
| 2026-12-01 | Android Dialog 和 Dropdown Menu 两轮通过 | 两个原生触屏场景及浅色、深色均通过。原始、复拍和候选的四张 1080×2400 截图逐像素一致，总览确认 Dialog 居中、菜单以底部面板展开 | `3292e26` / `761466e` 基准草稿 | [复拍报告](https://github.com/csdog/nsh-foundation/actions/runs/46704436096/artifacts/15518853872) |
| 2026-12-01 | Android Sheet 采样控制首轮 | Sheet 和计数探针两项原生断言通过。计数控制在输入段记录到 57.8 毫秒缺口，判为未验证。Sheet 入场有 11 个原始时间戳、只取得一个不同的中间姿态，动画门禁保留失败，基准未更新 | `400fbb5` / `761466e` 基准草稿 | [实拍报告与原始时间戳](https://github.com/csdog/nsh-foundation/actions/runs/46705205364/artifacts/15518213335) |
| 2026-12-01 | Windows Sheet WGC 连续采集首轮 | 硬件 D3D11 采集完成，三个端点的 RGB 逐像素一致，入场选出有效中间帧。关闭段相邻两个候选相隔 31.25 毫秒。前一帧恰好移动 2 px，后一帧局部面板边缘仍可见，现有选帧器的全局亮度条件未识别该边缘。两处读回约 1.1 毫秒，关闭门禁保留失败 | `976b798` / `eed2acf` | [连续实拍附件](https://github.com/csdog/nsh-foundation/actions/runs/46705352523/artifacts/15519352837) |
| 2026-12-01 | Windows Sheet 关闭相位复拍 | 独立定向复拍将关闭前等待从 800 毫秒改为 816 毫秒，改变输入落在显示时钟中的相位。使用相同采集、端点比较和中间帧门槛 | `0fb7b63` / `eed2acf` | [关闭相位复拍](https://github.com/csdog/nsh-foundation/actions/runs/46710088978) |
| 2026-12-01 | 首批对齐源码合并 | Web 静态及 Web、Linux、Windows、Android、iOS 的采集和比对全部通过。Cursor 检查通过，审查线程均已处理。源码已合并，基准草稿已转待审，等基准仓库检查后发布 | `487cab9` / `761466e` 基准候选 | [源码 PR](https://github.com/csdog/nsh-foundation/pull/2) · [五端门禁](https://github.com/csdog/nsh-foundation/actions/runs/46698949516) · [基准 PR](https://github.com/csdog/nsh-foundation-baselines/pull/4) |
| 2026-12-01 | Android FrameTimeline 本地候选 | 可选诊断并行保留原始 MP4、时钟 CSV、Perfetto trace 和日志。现有控制实拍的 19 帧全部匹配，异常元数据和采集失败模拟通过。目标图层及时间覆盖待模拟器验证 | `1dfd2be` 本地源码候选 | 与下一次 Sheet 诊断共用 Android 构建 |
| 2026-12-01 | 首批 130 张基准发布 | 基准仓库三项 Cursor 检查通过并完成合并。五端按批次复验 92 张静态截图，另启动五端已发布动画复验 | `487cab9` / `7f10de3` | [基准 PR](https://github.com/csdog/nsh-foundation-baselines/pull/4) · [动画复验](https://github.com/csdog/nsh-foundation/actions/runs/46711177373) |
| 2026-12-01 | Android 下一次 Sheet 诊断 | 发布后 Android 复验取到 Runner 后，已启动一次独立任务。同时采集录屏控制与 FrameTimeline，并查询 Carousel 取消所需的 Perfetto 输入事件数据源是否可用 | `58d3cc0` / `7f10de3` | [同批诊断](https://github.com/csdog/nsh-foundation/actions/runs/46712262255) |
| 2026-12-01 | Windows Dialog 和 Dropdown Menu 复拍 | 两轮合计 16 项原生断言通过，七张截图两轮及候选完全一致。浅色菜单仅标题文字抗锯齿的 7 个像素变化，保持逐像素门禁。下一批 Windows 表单采集合并复拍此菜单场景，共用一次构建 | `3292e26` / `761466e` 基准草稿 | [复拍报告](https://github.com/csdog/nsh-foundation/actions/runs/46704436196/artifacts/15522046606) |
| 2026-12-01 | Windows 菜单复拍与表单批次已启动 | 从已合并源码接入可选静态用例。菜单展开和 Checkbox、Input、Select 五个用例共用一次构建，每轮十二张，保持逐像素门禁 | `bdeac26` / `7f10de3` | [Windows 合批复拍](https://github.com/csdog/nsh-foundation/actions/runs/46712127446) |
| 2026-12-01 | 源码合并后的 Web 默认检查 | 源码合并触发的 Web 静态检查通过。日志确认该运行固定到发布前的基准，新增 24 张仍由发布后的定向复验核对 | `487cab9` / `eed2acf` | [默认 Web 检查](https://github.com/csdog/nsh-foundation/actions/runs/46710263928) · [新基准定向复验](https://github.com/csdog/nsh-foundation/actions/runs/46711177407) |
| 2026-12-01 | Web 已发布动画复验 | 独立回放全部 35 个检查点，最大差异 0.086%。新增的十张 Sheet 中最大差异 0.004%，其余九张逐像素一致。五端工作流还在采集其他平台 | `487cab9` / `7f10de3` | [Web 实拍](https://github.com/csdog/nsh-foundation/actions/runs/46711177373/job/142870930914) |
| 2026-12-01 | iOS 嵌套 Carousel 首轮实拍 | 常规切页和末张外滑的六张检查点逐像素一致。嵌套录屏和原生截图均已保留，外层 Forest 锚点未通过可见性校验，未生成可发布检查点 | `10a0f8c` / `761466e` 基准候选 | [原始实拍](https://github.com/csdog/nsh-foundation/actions/runs/46704565364/artifacts/15522498636) · [比对报告](https://github.com/csdog/nsh-foundation/actions/runs/46704565364/artifacts/15523920580) |
| 2026-12-01 | 发布后 iOS Runner 排队取消 | 静态和动画的首轮 iOS 作业在约 15 分钟内均未分配 `macos-15` Runner，未执行任何步骤。已单独重试静态作业。五端动画汇总完成后也单独重试了 iOS 采集 | `487cab9` / `7f10de3` | [iOS 静态](https://github.com/csdog/nsh-foundation/actions/runs/46711178017) · [五端动画](https://github.com/csdog/nsh-foundation/actions/runs/46711177373) |
| 2026-12-01 | iOS 嵌套 Carousel 原始帧排查 | 录屏按住帧为 1.840 秒，松手与内层稳定共用 3.030 秒的真实画面。外层滑动 300 点后 Forest 下缘仍可见，顶部锚点被固定标题栏遮挡。仅调整 iOS 测试锚点位置，维持现有位移与原始 PTS 门禁 | `10a0f8c` | [原始录屏与截图](https://github.com/csdog/nsh-foundation/actions/runs/46704565364/artifacts/15522498636) |
| 2026-12-01 | Web 新发布静态基准复验 | 六个定向用例共 24 张截图通过，日志确认两仓库的固定版本 | `487cab9` / `7f10de3` | [Web 静态复验](https://github.com/csdog/nsh-foundation/actions/runs/46711177407) |
| 2026-12-01 | Linux 新发布静态基准复验 | 18 张截图通过比较，Tabs 两个主题的键盘激活断言失败。使用含 `libxtst6` 的已推送验证分支复验焦点，并与复拍表单场景共用构建 | `487cab9` / `7f10de3`，复验 `bdeac26` | [原复验报告](https://github.com/csdog/nsh-foundation/actions/runs/46711177999/artifacts/15522414263) · [Linux 合批复验](https://github.com/csdog/nsh-foundation/actions/runs/46714791119) |
| 2026-12-01 | iOS 嵌套 Carousel 锚点修复候选 | 仅该测试场景的 iOS 锚点从距顶部 28 点移至距底部 28 点。按已实拍几何，预计落在关闭滚动后的可见区。格式检查通过，待现有 iOS 复验分配 Runner 后定向实拍 | `0776d6c` | [验证提交](https://github.com/csdog/nsh-foundation/commit/0776d6c7b18db8ca53094bd6e9e74a44721f43ab) |
| 2026-12-01 | Android 新发布静态基准复验 | 八个定向场景共 16 张截图及原生交互断言全部通过 | `487cab9` / `7f10de3` | [Android 静态复验](https://github.com/csdog/nsh-foundation/actions/runs/46711177272) |
| 2026-12-01 | Linux 已发布动画复验 | 本地独立回放 18 个检查点全部通过，最大差异 0.037%。五个新增 Sheet 检查点逐像素一致 | `487cab9` / `7f10de3` | [Linux 实拍](https://github.com/csdog/nsh-foundation/actions/runs/46711177373/job/142870931117) |
| 2026-12-01 | Windows Sheet WGC 定向复拍 | 保持原阈值，三个端点与原生截图的差异均为 0.000%，入场与关闭都选出了中间帧。Windows Sheet 尚无已发布参考帧，关闭需再取得独立成功录像 | `0fb7b63` / `eed2acf` | [连续帧与原始时间戳](https://github.com/csdog/nsh-foundation/actions/runs/46710088978/artifacts/15523992641) |
| 2026-12-01 | Android 动画复验遇到 ADB 掉线 | 六个测试的首轮均遇到模拟器掉线，自动复试仍有五个用例无法连接。保留失败，等待同一工作流其他平台完成后只重试受影响作业 | `487cab9` / `7f10de3` | [Android 作业](https://github.com/csdog/nsh-foundation/actions/runs/46711177373/job/142870930954) |
| 2026-12-01 | Windows Sheet 合格关闭帧与独立复拍 | 两轮入场差异 0.462%，低于 0.5% 门槛。已取得的关闭原始帧位移约 5 像素、遮罩暗度约 51%，符合现有选帧规则。用同一提交启动一次独立复拍，按原门槛校验五个检查点 | `0fb7b63` / `7f10de3` | [独立复拍](https://github.com/csdog/nsh-foundation/actions/runs/46715987938) |
| 2026-12-01 | Android ADB 重试路径排查 | 两次失败留下相同的模拟器日志和 QEMU 进程。ADB 短暂重连后重试复用了同一实例，约 20 秒后再次掉线。拟在验证为传输故障时重启受管模拟器，仅重试一次并保留真实断言和崩溃检查 | `487cab9` | [受影响作业](https://github.com/csdog/nsh-foundation/actions/runs/46711177373/job/142870930954) |
| 2026-12-01 | Windows 已发布动画复验 | 正式采集与比对通过。本地独立回放 13 个检查点，最大差异 0.299%。Sheet 的未发布证据仍由单独的定向任务验收 | `487cab9` / `7f10de3` | [Windows 实拍](https://github.com/csdog/nsh-foundation/actions/runs/46711177373/job/142870931328) |
| 2026-12-01 | 首批复验的运行器修复 | 合批修复 Linux XTEST 依赖和 Android 受管模拟器重启。模拟了已观测掉线、日志缺失、宿主崩溃、重启失败和其他设备，保留一次重试上限。独立只读复审通过，实际重启待 CI | `b7c911a` | [Android 首轮日志](https://github.com/csdog/nsh-foundation/actions/runs/46711177373/job/142870930954) |
| 2026-12-01 | 运行器修复提交 PR | Linux XTEST 与 Android 掉线恢复合为一个 PR，并包含本轮计划进度。iOS 静态第二次排队也未取得 Runner，GitHub 检查注明 macOS ARM64 容量受限。现有动画定向重试继续排队。PR 当前提交的 Cursor 三项检查通过，未留下未解决的审查线程，仍等 CI | `966d1b2` / `7f10de3` | [运行器修复 PR](https://github.com/csdog/nsh-foundation/pull/3) · [iOS 静态作业](https://github.com/csdog/nsh-foundation/actions/runs/46711178017/job/142882283645) |
| 2026-12-01 | Android Sheet 与 FrameTimeline 同场采集 | 原生两项断言和已发布入场帧比对通过。保存 13 个已对齐的录屏时间戳及原始 FrameTimeline，目标应用层和实际呈现时序待离线核对。独立计数控制仍缺少输入前后各 100 毫秒的有效采样。模拟器报告系统输入事件数据源已注册 | `58d3cc0` / `7f10de3` | [Android 诊断报告](https://github.com/csdog/nsh-foundation/actions/runs/46712262255/artifacts/15524561854) |
| 2026-12-01 | Android Sheet 原始时间线分析 | 13 个视频 PTS 均与 Winscope 的设备时钟对应。入场四个应用关联的 SurfaceFlinger 实际呈现，与对应录屏帧相差最多 4.283 毫秒。约 343、35、132 毫秒的相邻录屏区间内无额外的应用关联呈现。应用与合成侧均出现超时，不能据此确认是哪项代码导致。关闭仍待同样的定向实测 | `58d3cc0` | [原始录屏与 FrameTimeline](https://github.com/csdog/nsh-foundation/actions/runs/46712262255/artifacts/15524561854) |
| 2026-12-01 | Android Carousel 取消探针候选 | 独立测试 APK 保持固定触摸起始时间，支持 `CANCEL`、`UP` 和无移动对照。模拟注入分支及打包通过。必须用目标窗口分发、输入通道记录和实际轨道画面共同核验，APK 安装和模拟器实测待完成 | `9ba0ec1` 本地源码候选 | [已注册的数据源](https://github.com/csdog/nsh-foundation/actions/runs/46712262255/artifacts/15524561854) |
| 2026-12-01 | Windows 新发布静态基准复验 | 九个定向用例共 18 张截图及交互断言全部通过 | `487cab9` / `7f10de3` | [Windows 静态复验](https://github.com/csdog/nsh-foundation/actions/runs/46711177483) |
| 2026-12-01 | Windows 表单通过并定位菜单重复差异 | 两轮合计 24 项原生断言通过，Checkbox、Input、Select 十张逐像素一致。两次任务的浅色菜单首拍彼此一致，复拍也彼此一致，首拍与复拍每次均仅标题同 7 个像素不同。该菜单未批准，继续核对两轮采集条件 | `bdeac26` / `7f10de3` | [Windows 合批报告](https://github.com/csdog/nsh-foundation/actions/runs/46712127446/artifacts/15527140106) |
| 2026-12-01 | iOS 嵌套 Carousel 底部锚点复拍 | 发布后动画和修复 PR 的 iOS 作业已分别分配 Runner。独立定向任务保持常规切页和外滑检查，同时复拍嵌套底部锚点 | `0776d6c` / `7f10de3` | [iOS 定向复拍](https://github.com/csdog/nsh-foundation/actions/runs/46719099351) |
| 2026-12-01 | Linux XTEST 复验通过 | Tabs 双主题的键盘断言两轮均通过，两张截图复拍逐像素一致且通过已发布基准。Checkbox、Input、Select 共十张新截图也两轮逐像素一致 | `bdeac26` / `7f10de3` | [Linux 合批报告](https://github.com/csdog/nsh-foundation/actions/runs/46714791119/artifacts/15525477426) |
| 2026-12-01 | Android 取消手势采集接入候选 | 同一次测试启动采三组触屏流，分别保留窗口 ID、录屏 PTS、截图、注入日志及原始 Perfetto trace。模拟测试通过，真实目标窗口收件和轨道回弹待实拍 | `260f25b` 本地源码候选 | 等专用模拟器验证 |
| 2026-12-01 | iOS 静态重新排队 | 同一基准提交的动画复验和修复 PR 作业均已分配 Runner。取消的静态作业已单独重排，保持原始源码和基准输入 | `487cab9` / `7f10de3` | [iOS 静态复验](https://github.com/csdog/nsh-foundation/actions/runs/46711178017) |
| 2026-12-01 | Android 表单双主题复拍已启动 | Checkbox、Input 与 Select 的四个触屏场景共用一次构建，每轮八张。桌面表单已分别通过，移动端额外核对软键盘和选择面板 | `bdeac26` / `7f10de3` | [Android 表单复拍](https://github.com/csdog/nsh-foundation/actions/runs/46719515704) |
| 2026-12-01 | Windows 菜单抗锯齿定向探测 | 在每次正式截图前保存一张同窗口、同状态的诊断截图。首拍和复拍仍运行原菜单断言并按逐像素比对。用两轮诊断图判断差异是否与首次截图有关 | `4147cba` / `7f10de3` | [Windows 菜单探测](https://github.com/csdog/nsh-foundation/actions/runs/46719777339) |
| 2026-12-01 | Android Carousel 系统取消诊断已启动 | 仅手动启用受管 API 35 模拟器，在一次构建采集 `CANCEL`、`UP` 和无移动三组原始证据。注入结束只算采集完成，目标窗口实际收到取消、轨道位移和回弹须结合 trace 与录屏验收 | `ad8bc27` / `7f10de3` | [取消手势诊断](https://github.com/csdog/nsh-foundation/actions/runs/46719900172) |
| 2026-12-01 | Linux Input 候选人工画面核验 | 两轮像素一致，但输入成功截图只显示输入值，提交按钮和成功提示在视口外。错误提示贴近视口下缘。暂缓批准两种状态的四张 Linux 图，调整采集时的滚动和可见性断言，Windows 证据已显示完整表单 | `bdeac26` | [Linux 总览](https://github.com/csdog/nsh-foundation/actions/runs/46714791119/artifacts/15525477426) · [Windows 总览](https://github.com/csdog/nsh-foundation/actions/runs/46712127446/artifacts/15527140106) |
| 2026-12-01 | Linux Input 可见性复拍 | 测试提交表单后按需滚动，Email、Submit 和对应反馈均完整可见且留出底部空间才截图。仅复拍成功与错误两种状态及双主题，保持逐像素门禁 | `03d081b` / `7f10de3` | [Linux Input 复拍](https://github.com/csdog/nsh-foundation/actions/runs/46720488675) |
| 2026-12-01 | 运行器修复 PR 首批 CI 证据 | Web 静态通过，Web 的 35 个动画检查点和 Linux 的 18 个检查点通过独立回放，最大差异分别为 0.027% 和 0.037%。其他三端仍在运行 | `966d1b2` 的合并测试提交 `e0c51fd` / `7f10de3` | [Web 静态检查](https://github.com/csdog/nsh-foundation/actions/runs/46717203927) · [五端动画检查](https://github.com/csdog/nsh-foundation/actions/runs/46717203889) |
| 2026-12-01 | 修复 PR 的 Android 动画采集 | 六个原生用例首轮全部通过，无 ADB 恢复。Drawer、Carousel、Switch 的十六个检查点均通过独立回放，最大差异 0.089%。Sheet 两个端点逐像素一致，入场仅一个不同中间姿态且中间帧与基准差异 35.106%，保持门禁失败 | `e0c51fd` / `7f10de3` | [原始采集](https://github.com/csdog/nsh-foundation/actions/runs/46717203889/artifacts/15525723636) |
| 2026-12-01 | Android Sheet 原始帧逐张复核 | PR 实拍的 26 张原始帧均比对，最佳仍为 35.106%，前后相邻 PTS 相隔约 132 和 15 毫秒。控制诊断的两张真实开场帧分别为 2.501% 和 0.125%。没有更合适的现有原始帧，保持原门槛，等本轮其余 CI 完成后只重试 Android | `e0c51fd` / `7f10de3` | [PR 实拍](https://github.com/csdog/nsh-foundation/actions/runs/46717203889/artifacts/15525723636) · [独立诊断](https://github.com/csdog/nsh-foundation/actions/runs/46712262255) |
| 2026-12-01 | Android 取消探针首次模拟器启动 | 受管 API 35 调试镜像与测试 APK 安装通过。当前等待每个用例 45 秒，冷构建尚未完成就退出，三组无原始触屏证据。修复等待后再复测，结论仍未验证 | `ad8bc27` | [启动与安装证据](https://github.com/csdog/nsh-foundation/actions/runs/46719900172/artifacts/15527007891) |
| 2026-12-01 | Windows Sheet 独立复拍比对 | 同一提交两轮均取得有效中间帧，三端点逐像素一致，入场差异 0.374%。关闭差异 0.693%，超过 0.5% 门槛。继续离线核对两轮有效关闭姿态，暂缓入库 | `0fb7b63` | [原始重复实拍](https://github.com/csdog/nsh-foundation/actions/runs/46715987938/artifacts/15524694438) |
| 2026-12-01 | Android Carousel 冷构建修复并复跑 | 首次就绪最多等 20 分钟，后续仍是 45 秒。冷构建、提前退出、超时和进程清理通过模拟。复跑保留原生测试日志，触屏和录屏门槛保持原样 | `02a1364` | [真实复跑](https://github.com/csdog/nsh-foundation/actions/runs/46721816741) |
| 2026-12-01 | 运行器修复 PR 的 Windows 动画 | 当前合并测试提交的 13 个已发布检查点通过独立回放，最大差异 0.158% | `e0c51fd` / `7f10de3` | [Windows CI 实拍](https://github.com/csdog/nsh-foundation/actions/runs/46717203889/job/142892614989) |
| 2026-12-01 | Windows Sheet 关闭原始帧复核 | 第三轮只有一帧满足原选帧条件。差异位于面板边缘和内部，按测得边缘对齐一像素使内部差异增加。现有录屏找不到可替换的合格帧，先调查同一构建内提高真实采样覆盖的方法 | `0fb7b63` | [整段实录与 PTS](https://github.com/csdog/nsh-foundation/actions/runs/46715987938/artifacts/15524694438) |
| 2026-12-01 | Android Sheet 开关同一构建验证 | 定向任务只运行打开和关闭，分别保存原始视频、时钟表和 FrameTimeline。打开使用固定已发布基准；关闭当前没有参考帧，仅采集供离线核对 | `dc49877` / `7f10de3` | [开关合批实拍](https://github.com/csdog/nsh-foundation/actions/runs/46722607232) |
| 2026-12-01 | iOS 已发布动画复验 | 第二次定向分配 Runner 后，Drawer、Carousel、边界外滑与两种 Switch 共十八张检查点全部通过正式比对。待完成首批 iOS 静态复验 | `487cab9` / `7f10de3` | [iOS 比对](https://github.com/csdog/nsh-foundation/actions/runs/46711177373/job/142912615881) |
| 2026-12-01 | 静态候选整理 | 按五份审核的来源 SHA 复核并生成索引。Linux 十四张、Windows 十七张、Android 四张已暂存，本地基准分支独立于已发布内容 | `49eea28` 本地基准候选 | [Linux 批次](https://github.com/csdog/nsh-foundation/actions/runs/46714791119) · [Windows 批次](https://github.com/csdog/nsh-foundation/actions/runs/46712127446) |
| 2026-12-01 | Windows Sheet 四个固定时间点实拍 | 一次 Native Shell 构建内依次采集 800、808、816、824 毫秒的关闭等待。每次使用独立窗口和原始帧，保留全部结果，等待实拍证据 | `94ecfd7` / `7f10de3` | [采集批次](https://github.com/csdog/nsh-foundation/actions/runs/46723015019) |
| 2026-12-01 | Android 表单复拍遇到 ADB 掉线 | 首轮浅色 Checkbox 通过，深色场景中宿主离开，后续六个用例均报告 ADB 离线。第二轮八项原生断言全部通过。首轮缺少七张，整批未批准，先核对恢复策略与第二轮画面 | `bdeac26` / `7f10de3` | [Android 表单报告](https://github.com/csdog/nsh-foundation/actions/runs/46719515704/artifacts/15529740347) |
| 2026-12-01 | P5 两端合批复拍 | Android 第二轮画面完整显示表单反馈、Checkbox 禁用项与 Select 选中结果，首轮掉线后已在同一源码定向重跑。iOS 的两个弹层和四个表单相关用例共用一次构建，每轮十二张 | `bdeac26` / `7f10de3` | [Android 定向重跑](https://github.com/csdog/nsh-foundation/actions/runs/46723521746) · [iOS 合批](https://github.com/csdog/nsh-foundation/actions/runs/46723572136) |
| 2026-12-01 | Linux Input 视口探测失败 | 首拍四个用例均在截图前找不到滚动容器，因无截图跳过复拍。Input 页的实际滚动容器由路由提供，原用例误用了 Drawer 的容器。四张图保持暂缓，改用 Input 路由 ID 与固定窗口高度后复拍 | `03d081b` | [失败与原生日志](https://github.com/csdog/nsh-foundation/actions/runs/46720488675/artifacts/15529575978) |
| 2026-12-01 | Linux Input 路由修复复拍 | 使用 Input 路由提供的真实滚动 ID 和固定 1280×900 窗口核对可见性。失败报告包含目标边界与滚动量。模拟验证通过，新的双主题两轮比较已启动 | `aca1f04` / `7f10de3` | [Linux Input 定向复拍](https://github.com/csdog/nsh-foundation/actions/runs/46724321834) |
| 2026-12-01 | 修复 PR 的 Android 同一提交重试 | Web、Linux、Windows、iOS 动画比对均通过，Web 静态通过。仅重试失败的 Android 作业，保持六个原生用例、原始门槛和已发布基准 SHA | `966d1b2` / `7f10de3` | [iOS 比对](https://github.com/csdog/nsh-foundation/actions/runs/46717203889/job/142918666205) · [Android 重试](https://github.com/csdog/nsh-foundation/actions/runs/46717203889/job/142919176434) |
| 2026-12-01 | iOS 新发布静态基准复验 | 八个定向用例共 16 张截图及原生交互断言全部通过。五端首批 92 张图像均已复验，Linux 键盘修复待源码合并 | `487cab9` / `7f10de3` | [iOS 静态复验](https://github.com/csdog/nsh-foundation/actions/runs/46711178017/job/142899553828) |
| 2026-12-01 | Android 取消探针复跑进入原生测试 | 冷构建完成，三组都启动并显示 Carousel。首张可见性和控件的组合断言未通过，尚未注入触摸，继续核对布局与选择器。已保留 JUnit 与原生进程日志 | `02a1364` | [复跑报告](https://github.com/csdog/nsh-foundation/actions/runs/46721816741/artifacts/15530010877) |
| 2026-12-01 | Android 取消手势靶点复拍 | 取消手势从已通过 Android 基准验证的 Carousel 区域中心开始。起始首张和 Previous 禁用断言保留，后续若失败分别记录首张、两个按钮、轮播区域及启动截图。九个模拟路径通过，实拍已提交 | `6e22517` | [三组实拍](https://github.com/csdog/nsh-foundation/actions/runs/46725936684) |
| 2026-12-01 | iOS 底部锚点首轮通过 | 嵌套录屏 205 帧、19 次变化。原始视频 2.287 秒为按住，2.645 秒为松手及内层稳定，外层锚点纵向移动 314 点。既有常规切页和末张外滑的六个检查点逐像素一致，同一提交的独立复拍已开始 | `0776d6c` / `7f10de3` | [首轮实拍](https://github.com/csdog/nsh-foundation/actions/runs/46719099351/artifacts/15530760368) · [独立复拍](https://github.com/csdog/nsh-foundation/actions/runs/46726336578) |
| 2026-12-01 | Android Sheet 开关合批回报 | 两个原生用例均通过，入场仍仅一帧不同中间姿态。关闭实录 14 张原始帧，选出合格中间帧，暂缺已发布参考图。两段 FrameTimeline 与原始时钟已保留，继续离线核对 | `dc49877` / `7f10de3` | [开关原始实录](https://github.com/csdog/nsh-foundation/actions/runs/46722607232/artifacts/15528167920) |
| 2026-12-01 | Windows 菜单截图预采集排查 | 四张同窗口探测图分别与随后的正式图逐像素一致。浅色首拍和复拍仍重复同一组 7 个差异像素，暗色一致。排除简单预采集方案，继续核对两轮渲染环境 | `4147cba` | [Windows 探测附件](https://github.com/csdog/nsh-foundation/actions/runs/46719777339/artifacts/15527753236) |
| 2026-12-01 | Android Sheet 开关时间线复核 | 对齐全部 27 张原始录像帧。开场与关闭的系统呈现时刻分别与录像在 0.776 和 9.977 毫秒内吻合，过渡缺口无额外应用图层呈现。关闭采到中间姿态，两端点均与既有状态逐像素一致，中间帧与历次候选仍不稳定 | `dc49877` | [原始录屏与时间线](https://github.com/csdog/nsh-foundation/actions/runs/46722607232/artifacts/15528167920) |
| 2026-12-01 | Windows 菜单共享宿主验证 | 用零匹配测试先构建同一原生宿主。两轮实拍沿用同一启动流程，逐轮记录宿主 SHA-256 与原始画面。仅运行该菜单的双主题，逐像素门槛保持原样 | `d81da48` / `7f10de3` | [同宿主复拍](https://github.com/csdog/nsh-foundation/actions/runs/46727541959) |
| 2026-12-01 | Android 八张表单复拍通过 | 四个触屏用例的两轮原生断言通过，八张首拍、复拍及候选完全一致。人工核对反馈、按钮、Checkbox 和 Select 可见，已加入本地基准候选，共四十三张 | `bdeac26` / `7f10de3`，本地基准候选 `dd1ebd2` | [Android 双主题审核](https://github.com/csdog/nsh-foundation/actions/runs/46723521746/artifacts/15533045372) |
| 2026-12-01 | Linux Input 路由复跑仍未取图 | 已使用真正的 Input 滚动容器，滚动后测试驱动仍报告 Email 位于 y=2177 且被裁切。首拍四个用例均保留失败，继续核对坐标来源和复用 Field Group 的独立夹具，不接受只看到部分表单的图 | `aca1f04` | [原生失败日志](https://github.com/csdog/nsh-foundation/actions/runs/46724321834/artifacts/15531631124) |
| 2026-12-01 | Linux Input 独立 Field Group 复拍 | 测试夹具复用文档注册的同一 Rust Field Group，真实输入和 Enter 断言仍保留。Email、Submit 和反馈完整可见才截图，失败保留几何和诊断画面。四张候选图重新做双主题两轮审核 | `90d1f58` / `7f10de3` | [Linux 复拍](https://github.com/csdog/nsh-foundation/actions/runs/46729113158) |
| 2026-12-01 | Windows Sheet 四时点实拍结果 | 一次构建完成四个独立窗口，四项原生断言及所有关闭选帧通过，824 毫秒场景的入场选帧失败。十二个原生端点均逐像素一致。关闭帧与先前候选的最佳差异 0.743%，四轮内部最佳差异 0.888%，均高于 0.5%，暂缓入库 | `94ecfd7` | [四轮原始证据](https://github.com/csdog/nsh-foundation/actions/runs/46723015019/artifacts/15533302005) |
| 2026-12-01 | Android Carousel 三组采集完成 | 修正起点后，三项原生断言通过，原始录屏、PTS、窗口与 Perfetto trace 均已归档。采集任务通过，目标窗口收件及画面回弹仍待离线验收 | `6e22517` | [原始证据](https://github.com/csdog/nsh-foundation/actions/runs/46725936684/artifacts/15532873411) |
| 2026-12-01 | PR Android 第二次仍缺合格 Sheet 帧 | 原生六项再次全部通过，Sheet 仍少于两个不同中间姿态。禁止继续盲目重跑整批，核对原始 PTS 后只在证据充分时补录 Sheet 一次，保留首轮与原门禁 | `966d1b2` / `7f10de3` | [Android 第二次实拍](https://github.com/csdog/nsh-foundation/actions/runs/46717203889/artifacts/15532894099) |
| 2026-12-01 | Android 系统取消窗口收件与轨道验证 | 同一触摸流含 DOWN、10 个 MOVE 和 CANCEL，目标 Native Shell 窗口收到并完成同一通道序列，没有 UP。原始录屏证明轨道移动约 107.81 点后回到首张。UP 对照仅收到 UP。无移动对照确认只有 DOWN 和 CANCEL、两端点一致，但原始录屏缺按住画面，三组证据仍待补齐 | `6e22517` | [录屏、原始 PTS 与窗口 trace](https://github.com/csdog/nsh-foundation/actions/runs/46725936684/artifacts/15532873411) |
| 2026-12-01 | iOS P5 首轮审核 | Dialog、Checkbox、Select 六张首拍与复拍完全一致，单独保存。Dropdown Menu 有三次搜索入口失败，Input 四个状态两轮均未完成原生等待条件。整批暂未入库，接下来核对目录导航和输入链路 | `bdeac26` / `7f10de3` | [iOS 合批报告](https://github.com/csdog/nsh-foundation/actions/runs/46723572136/artifacts/15532749649) |
| 2026-12-01 | Android Sheet 单项补拍候选 | 仅六项 JUnit 均通过、其他录屏可用、首轮 Sheet 两端点可见且唯一真实中间帧旁原始 PTS 缺口超过或等于 100 毫秒时，复用已有构建补拍一次。保留原证据、原帧门槛，并核对第二轮端点逐像素一致。两份真实失败和十二个模拟流程通过触发条件检查。独立审查后已核验 JUnit 根与套件计数、原始 PTS 一致性，以及超时进程组清理。两次真实失败仍满足补拍条件 | `15c6eed` 源码候选 | [Android 原复验](https://github.com/csdog/nsh-foundation/actions/runs/46717203889) |
| 2026-12-01 | 修复 PR 更新单项补拍 | 确认 JUnit 根与套件计数、原始 PTS 和超时清理后，一次推送合并复验进度。新提交重新进入 Cursor 和 CI，采集门槛不改 | `5b8b7f9` / `7f10de3` | [源码 PR](https://github.com/csdog/nsh-foundation/pull/3) · [新动画检查](https://github.com/csdog/nsh-foundation/actions/runs/46732143801) |
| 2026-12-01 | iOS 菜单与 Input 定向复拍 | 菜单走精确目录入口。Input 用真实 Rust Field Group 与平台键入、Return 和可见反馈断言，失败保留实际输入值和画面。只复拍未通过的三个用例，两轮各六张 | `e515c79` / `7f10de3` | [iOS 定向实拍](https://github.com/csdog/nsh-foundation/actions/runs/46732148451) |
| 2026-12-01 | Android 无移动对照补证 | 同一轮三组触摸流仍保留原始录屏与 PTS。无移动组按住期间另取一张系统截图，记录设备时间区间，在取消后编码。用 trace 对齐收件和取消，验证轨道静止 | `8cf866e` | [窗口收件及截图实拍](https://github.com/csdog/nsh-foundation/actions/runs/46732179270) |
| 2026-12-01 | Linux Input 完整画面通过 | 使用独立 Field Group 复拍，四张浅色、深色截图两轮完全一致。人工确认完整输入值、Reset、Submit 和反馈，四张补入本地候选，合计四十七张 | `90d1f58` / `7f10de3`，本地基准 `aa1a65f` | [Linux 审核](https://github.com/csdog/nsh-foundation/actions/runs/46729113158/artifacts/15533363759) |
| 2026-12-01 | Windows 同宿主结果 | 零测试预构建后，两轮前后宿主 SHA-256 一致，两轮原生断言均通过。浅色 My Account 仍在同一矩形出现 7 个像素差异。排除预构建作为单独修复，保留未批准状态和门槛 | `d81da48` | [预构建与对比报告](https://github.com/csdog/nsh-foundation/actions/runs/46727541959/artifacts/15532558937) |
| 2026-12-01 | iOS 六张静态候选整理 | 核对 Dialog、Checkbox、Select 的六个具名用例均在两次原生采集中通过，逐像素一致，画面与对应状态相符。分别保留，Input 和 Dropdown Menu 仍待单独复验。候选累计五十三张 | `bdeac26` / `7f10de3`，本地基准 `2cd0253` | [原始审核](https://github.com/csdog/nsh-foundation/actions/runs/46723572136/artifacts/15532749649) |
| 2026-12-01 | 嵌套 Carousel 源码本地集成 | 四个 Android、iOS 嵌套用例提交与修复 PR 进行了本地集成。保留原始 PTS 和 Sheet 补拍；合成录屏及默认计划验证通过。iOS 独立实拍仍待验。后续加入默认 Android 批次时须同时覆盖新增用例与 Sheet 补拍的批次匹配 | `0cb9b35` 本地候选 | [iOS 独立复拍](https://github.com/csdog/nsh-foundation/actions/runs/46726336578) |
| 2026-12-01 | Sheet 补拍归档审查 | 独立审查与 Cursor 指出两处：归档报告挪层后链接不正确，补拍失败时主报告与原路径缺少首轮 Sheet 帧。已确认，应保持原帧和首轮报告可查，成功才替换标准比较输入。当前 CI 保留继续观察 | `5b8b7f9` | [归档相对路径](https://github.com/csdog/nsh-foundation/pull/3#discussion_r4760136479) · [失败后的原帧](https://github.com/csdog/nsh-foundation/pull/3#discussion_r4760195476) |
| 2026-12-01 | 嵌套 Carousel 批次兼容 | 本地候选明确接受原六用例或恰好多一个已发布嵌套的七用例，JUnit、原始 PTS 和其他失败限制保持。十五种模拟路径通过，待映射到最终已合并的运行器源码 | `3cd7d08` 本地候选 | [嵌套独立实拍](https://github.com/csdog/nsh-foundation/actions/runs/46726336578) |
| 2026-12-01 | Sheet 补拍归档修复 | 本地复验确认失败时仍可用首轮截图及报告执行正式比对，成功时才替换。六用例和拟新增嵌套后的七用例报告链接均可解析。先保留当前五端运行，以取得 Android 实际采集结果 | `c3a1ca3` 本地候选 | [当前五端运行](https://github.com/csdog/nsh-foundation/actions/runs/46732143801) · [补拍归档审查](https://github.com/csdog/nsh-foundation/pull/3#discussion_r4760195476) |
| 2026-12-01 | 运行器修复首轮 CI | 当前 PR 的 Web 静态比对、Web 动画采集和 Linux 动画采集已通过。继续保留 Android 补拍实测，避免新推送取消正在执行的任务 | `5b8b7f9` / `7f10de3` | [Web 静态](https://github.com/csdog/nsh-foundation/actions/runs/46732143686) · [五端动画](https://github.com/csdog/nsh-foundation/actions/runs/46732143801) |
| 2026-12-01 | P3 与 P5 合批准备 | 已整合候选，10 组本地检查通过，覆盖入口、时钟、主题及减少动态效果。P5 的 iOS 定向任务因 macOS ARM64 容量未获 Runner，未进入采集，待当前两项 iOS 实拍结束后重排 | `32ed064` 本地整合候选 · `e515c79` 定向 iOS | [定向 iOS 的调度结果](https://github.com/csdog/nsh-foundation/actions/runs/46732148451/job/142946280433) |
| 2026-12-01 | Android 取消的无移动对照 | 原生三项测试通过。模拟器画面显示 Pixel Launcher 无响应弹窗，三条采集都在触摸注入前停止。保持未验证，已按同一源码仅重跑该任务一次 | `8cf866e` | [失败时的实拍附件](https://github.com/csdog/nsh-foundation/actions/runs/46732179270/artifacts/15534094234) · [定向复跑](https://github.com/csdog/nsh-foundation/actions/runs/46732179270/attempts/2) |
| 2026-12-01 | PR #3 Android 与 Windows 动画 | 两端的动画采集通过。Android 首轮 6/6 原生测试通过，Sheet 有两次中间姿态变化，本轮无需补拍。正式比对等待同批 iOS 采集结束 | `5b8b7f9` / `7f10de3`。CI 合并提交 `c0e006f` 与该 PR head 的树一致 | [Android 首轮证据](https://github.com/csdog/nsh-foundation/actions/runs/46732143801/artifacts/15536690313) · [Windows 采集](https://github.com/csdog/nsh-foundation/actions/runs/46732143801/job/142946366767) |
| 2026-12-01 | iOS 纵向嵌套 Carousel 独立复拍 | 内层四张逐像素一致。视频证实外层在两轮中分别移动 314.00 和 285.34 点，稳定态差异 3.177%，超出 3% 门槛。同批的末张外滑也缺少稳定态。保留原始录屏，拟用真实按住和释放降低外侧手势的速度变化，再定向采集 | `0776d6c` / `7f10de3` | [首拍](https://github.com/csdog/nsh-foundation/actions/runs/46719099351/artifacts/15530760368) · [独立复拍](https://github.com/csdog/nsh-foundation/actions/runs/46726336578/artifacts/15536800140) |
| 2026-12-01 | iOS P5 定向运行重排 | 嵌套 Carousel 任务结束后，按同一源码仅重跑 Dropdown Menu 和 Input 的 iOS 检查 | `e515c79` / `7f10de3` | [定向复跑](https://github.com/csdog/nsh-foundation/actions/runs/46732148451/attempts/2) |
| 2026-12-01 | PR #3 五端动画复验 | 五端采集及正式逐帧比对全部通过，Web 静态比对也已通过。Android Sheet 首轮入场逐帧差异为 0.401%，两端点无差异。归档审查修复及进度合批提交后须按新 head 复验 | `5b8b7f9` / `7f10de3` | [五端采集与比对](https://github.com/csdog/nsh-foundation/actions/runs/46732143801) · [Web 静态](https://github.com/csdog/nsh-foundation/actions/runs/46732143686) |
| 2026-12-01 | iOS 嵌套 Carousel 释放复验 | 仅调整外侧拖动，真实触点移动后停留 200 毫秒再抬手。保留内层检查点、外层最小位移、固定比较门槛和原始 PTS。五组本地模拟通过，已启动单用例原生采集 | `61d858d` / `7f10de3` | [定向 iOS 实拍](https://github.com/csdog/nsh-foundation/actions/runs/46737672336) |
| 2026-12-01 | Windows 浅色菜单同阶段复验 | 三个独立作业的首拍三张逐像素一致，复拍三张也一致。两个阶段始终只差 7 个像素。根据根目录 AGENTS.md 的同阶段复验流程，追加一次同源码、同基准且仅采首拍的作业。新旧首拍须逐像素相同才可入库 | `bdeac26` / `7f10de3` | [表单批次首拍](https://github.com/csdog/nsh-foundation/actions/runs/46712127446/artifacts/15527140106) · [同宿主诊断](https://github.com/csdog/nsh-foundation/actions/runs/46727541959/artifacts/15532558937) · [独立首拍](https://github.com/csdog/nsh-foundation/actions/runs/46738549202) |
| 2026-12-01 | PR #3 归档修复复审 | Cursor Bugbot 无发现，Security Reviewer 和审批检查通过。Codex 代码审查无发现，安全审查状态已完成。Web 静态比对已通过，五端动画等待原生采集结束 | `fc0d915` / `7f10de3` | [Codex 审查摘要](https://github.com/csdog/nsh-foundation/pull/3#issuecomment-7321277777) · [Bugbot](https://github.com/csdog/nsh-foundation/runs/142966635058) · [Web 静态](https://github.com/csdog/nsh-foundation/actions/runs/46737879873) · [五端动画](https://github.com/csdog/nsh-foundation/actions/runs/46737879854) |
| 2026-12-01 | Windows Sheet 显示时间线 | 已用历史 WGC 时间戳和模拟 ETW 验证关联、丢失及权限失败分支。运行器只在定向诊断中启动校验过 SHA-256 的 PresentMon。真实 Windows 任务从同一构建采集两轮，WGC 的原门槛继续生效 | `37c4e42` / `7f10de3` | [定向采集](https://github.com/csdog/nsh-foundation/actions/runs/46740056395) |
| 2026-12-01 | Android Carousel 三组取消证据 | 三项原生测试通过。窗口 trace 分别确认 `DOWN → 10 MOVE → CANCEL`、`DOWN → 10 MOVE → UP` 和 `DOWN → CANCEL`，三组事件均由目标窗口完成。取消组实拍位移 107.81 点，接收取消约 309 毫秒后回到首张。无移动 PNG 的完整 147.379 毫秒采样区间在 DOWN 完成与 CANCEL 分发之间，轮播区域和两端点逐像素一致。无移动录屏缺少按住帧，按住姿态由独立 PNG 证明 | `8cf866e` | [原始视频、PTS、PNG 与窗口 trace](https://github.com/csdog/nsh-foundation/actions/runs/46732179270/artifacts/15538665826) |
| 2026-12-01 | iOS Dropdown Menu 两主题 | 两轮的浅色、深色各通过原生断言。各主题首拍、复拍和候选 PNG 字节一致，菜单完整显示至 Log out，禁用项可见。两张已整理到本地基准候选 | `e515c79` / `7f10de3`，候选 `da170f9` | [原生运行和截图](https://github.com/csdog/nsh-foundation/actions/runs/46732148451/artifacts/15537626656) |
| 2026-12-01 | iOS Input 首字母自动大写 | 两轮均读到 `Sam@example.com` 或 `Invalid`。候选先经原生硬件键输入小写首字母，再用软件键盘输入余下字符，继续严格检查原值、真实 Return 和反馈。32 组成功及 12 组失败模拟通过，已启动真实模拟器复验 | `b2539c3` / `7f10de3` | [原生失败日志与诊断图](https://github.com/csdog/nsh-foundation/actions/runs/46732148451/artifacts/15537626656) · [Input 定向复验](https://github.com/csdog/nsh-foundation/actions/runs/46742377022) |
| 2026-12-01 | PR #3 Android 复验失败定位 | CI 测试树与 PR head 一致。首轮 6/6 原生断言通过，但 Pixel Launcher 无响应弹窗遮挡录屏。现有有界重试采到 Drawer 后 ADB 离线，其余五项止于采集前。Sheet 专用补拍未触发。等待同批结束后只复跑 Android 作业 | `fc0d915` / `7f10de3` | [两轮原始报告与窗口截图](https://github.com/csdog/nsh-foundation/actions/runs/46737879854/artifacts/15539156772) |
| 2026-12-01 | 下一批移动端本地整合 | 两项 iOS 测试修正已合入待审的本地分支。10 组入口、时钟、主题与减少动态效果检查通过，等待各自模拟器采集后再决定是否一并提交 | `0c13db2` 本地整合 | [嵌套 Carousel 的 iOS 模拟器任务](https://github.com/csdog/nsh-foundation/actions/runs/46737672336) · [Input 的 iOS 模拟器任务](https://github.com/csdog/nsh-foundation/actions/runs/46742377022) |
| 2026-12-01 | iOS 嵌套 Carousel 首次停留后抬手 | 原生采集通过，保留 97 张原始帧和 13 次画面变化。按住、松手与内层稳定时序可核对，四个内层检查点和此前两组图片逐像素一致。外层移动约 71.3 点。已启动同一提交的独立任务，仍按 3% 门槛逐帧比对 | `61d858d` / `7f10de3` | [首轮原始报告](https://github.com/csdog/nsh-foundation/actions/runs/46737672336/artifacts/15538977924) · [独立复拍](https://github.com/csdog/nsh-foundation/actions/runs/46743887015) |
| 2026-12-01 | Android 模拟器就绪候选 | 本地验证了 ADB 连接、系统服务、用户解锁连续探测，以及探测超时和既有重试上限。候选在独立分支，先看 PR #3 同一提交的定向复跑结果 | `8c037ce` 本地候选 | [原始环境失败证据](https://github.com/csdog/nsh-foundation/actions/runs/46737879854/artifacts/15539156772) |

[静态采集与报告说明](../apps/docs/tests/baselines/README.md) · [动画采集与验收 SOP](animation-baseline-sop.md)
