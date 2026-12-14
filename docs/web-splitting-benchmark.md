# Web 自动分包验收

2026-12-12。基准为 Sites v126 对应的 `4cc5841`，分包版主模块为 `nsh.3b2bce1f4c.wasm`。两版均在本地使用 NSH 0.9.0 的 release Web 包，以 gzip 回放。MB 按十进制计算。

## 自动化分工

- NSH 的 Web 构建使用体积优化、fat LTO 和 strip，识别 TSX 动态导入，生成 JS、关联的 Wasm 模块和字体加载清单。浏览器复用已加载的模块。
- 本项目的 [build.rs](../apps/docs/build.rs) 根据 [docs_routes.in](../apps/docs/src/docs_routes.in) 生成 Rust 组件注册。[generate-tsx.rs](../scripts/generate-tsx.rs) 读取同一张表生成逐组件动态导入，并扫描字体目录。运行 [scripts/docs-web.sh](../scripts/docs-web.sh) 即可，生成文件在 `.nsh/` 下，无需提交。单独调用 nsh package 不会执行这个项目生成器。
- 本次生成 65 个组件文章入口。Drawer 是首页，直接链接。示例按页和标题在编译期解析，避免共享运行时索引引用所有文章源码。TSX 运行示例集合在首次点击 Run example 时加载。Create、Typeset 是单独接入的页面，Blocks 和 Charts 仍在主包。
- 全站保留 Geist 和 Geist Mono。Create 按预设、悬停和选中状态请求字体，默认再加载 Inter。Typeset 仍加载全部预览字体。安装命令使用单色样式，文章代码靠近视口后才需要语法数据。

## 成本和收益

首页冷启动下载减少 48.6%，主 Wasm 的 gzip 体积减少 25.4%。已发布目录的本地构建体积从 66.44 增至 70.08 MB，全部 Wasm 的 gzip 体积合计从 4.90 增至 5.21 MB。分包减少每次导航的下载量，用户浏览更多页面后仍会产生额外下载。

沿用[项目 benchmark](project-performance-benchmark.md) 的 3 轮中位数，复用 v126 的原始采样。Loaded Wasm 是每次导航请求的主模块和分包之和。客户端体积含 HTML 和首屏就绪后 450 ms 内完成的子资源。手机采用 Chromium 触屏模拟。

Chromium 151.0.7922.34 · gzip · unthrottled · Linux-6.18.64-x86_64-with-glibc2.41

| Artifact | Before | After |
| --- | ---: | ---: |
| Static directory | 66,436,057 B | 70,075,288 B |
| Main Wasm (identity) | 19,708,563 B | 10,714,840 B |
| Main Wasm (gzip) | 4,899,100 B | 3,652,570 B |
| Main Wasm (br) | 3,231,269 B | 2,515,442 B |

| Profile | Route | Activity | First view ms | Client MB | Loaded Wasm MB | Fonts MB | V8 heap MB | Wasm linear MB | FPS | p95 frame ms |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| desktop | home | scroll | 1123 → 596 | 7.49 → 3.85 | 4.90 → 3.65 | 1.63 → 0.05 | 5.45 → 6.52 | 42.93 → 23.20 | 60.00 → 53.81 | 16.8 → 16.8 |
| desktop | accordion | scroll | 984 → 612 | 7.49 → 3.86 | 4.90 → 3.66 | 1.63 → 0.05 | 5.18 → 5.82 | 36.24 → 23.00 | 60.00 → 56.38 | 16.7 → 16.8 |
| desktop | carousel | scroll | 989 → 819 | 7.49 → 3.86 | 4.90 → 3.66 | 1.63 → 0.05 | 6.12 → 5.98 | 36.57 → 23.27 | 60.00 → 60.00 | 16.8 → 16.8 |
| desktop | blocks | scroll | 1109 → 1146 | 6.68 → 3.87 | 4.90 → 3.65 | 1.63 → 0.05 | 8.11 → 8.64 | 39.91 → 39.98 | 59.54 → 59.13 | 16.7 → 16.8 |
| desktop | charts | scroll | 1023 → 845 | 6.66 → 3.85 | 4.90 → 3.65 | 1.63 → 0.05 | 8.06 → 8.58 | 37.88 → 37.62 | 60.00 → 60.00 | 16.7 → 16.8 |
| desktop | typeset | scroll | 805 → 1041 | 6.66 → 5.47 | 4.90 → 3.70 | 1.63 → 1.63 | 6.57 → 5.90 | 23.07 → 22.68 | 60.00 → 59.57 | 16.7 → 16.7 |
| desktop | create | icon_hover | 1247 → 1138 | 6.66 → 4.14 | 4.90 → 3.90 | 1.63 → 0.09 | 6.11 → 10.20 | 31.46 → 31.33 | 48.67 → 48.59 | 33.4 → 33.4 |
| phone | home | scroll | 1156 → 558 | 7.49 → 3.85 | 4.90 → 3.65 | 1.63 → 0.05 | 5.31 → 6.79 | 41.81 → 21.63 | 60.01 → 58.79 | 16.7 → 16.8 |
| phone | accordion | scroll | 879 → 655 | 7.49 → 3.86 | 4.90 → 3.66 | 1.63 → 0.05 | 6.07 → 6.95 | 35.72 → 21.76 | 60.00 → 60.00 | 16.8 → 16.8 |
| phone | carousel | scroll | 972 → 571 | 7.49 → 3.86 | 4.90 → 3.66 | 1.63 → 0.05 | 6.53 → 7.31 | 35.59 → 22.54 | 60.00 → 60.01 | 16.8 → 16.7 |
| phone | blocks | scroll | 644 → 423 | 6.70 → 3.89 | 4.90 → 3.65 | 1.63 → 0.05 | 6.37 → 7.06 | 22.15 → 19.99 | 60.00 → 60.00 | 16.8 → 16.7 |
| phone | charts | scroll | 955 → 784 | 6.66 → 3.85 | 4.90 → 3.65 | 1.63 → 0.05 | 7.43 → 7.96 | 37.42 → 37.42 | 60.00 → 60.00 | 16.7 → 16.7 |
| phone | typeset | scroll | 732 → 947 | 6.66 → 5.47 | 4.90 → 3.70 | 1.63 → 1.63 | 6.39 → 5.85 | 22.35 → 22.48 | 60.00 → 59.41 | 16.7 → 16.8 |
| phone | create | icon_touch_switch | 1033 → 967 | 6.66 → 4.14 | 4.90 → 3.90 | 1.63 → 0.09 | 6.04 → 7.04 | 31.33 → 30.54 | 58.14 → 55.80 | 16.8 → 16.8 |

桌面首页滚动从 60.00 降至 53.81 FPS。首次滚动到代码区时，约 0.83 MB 的语法数据在交互期间加载。Create 桌面悬停从 48.67 到 48.59 FPS，首屏 V8 已用堆快照从 6.11 增至 10.20 MB。Typeset 首屏和首次切页变慢。

### 受限网络

手机视口 10 Mbps、40 ms 延迟。限速时仅统计采样窗口内完成的资源，下载量不能与不限速场景直接比较。

| Profile | Route | Activity | First view ms | Client MB | Loaded Wasm MB | Fonts MB | V8 heap MB | Wasm linear MB | FPS | p95 frame ms |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| phone | home | scroll | 6534 → 4154 | 6.66 → 3.85 | 4.90 → 3.65 | 1.63 → 0.05 | 6.90 → 7.37 | 22.15 → 21.63 | 51.13 → 60.00 | 16.8 → 16.8 |
| phone | create | icon_touch_switch | 6838 → 5162 | 6.66 → 4.14 | 4.90 → 3.90 | 1.63 → 0.09 | 6.22 → 7.26 | 31.33 → 30.54 | 58.17 → 55.07 | 16.7 → 16.8 |

### 首次切页

本地不限速桌面，3 个全新上下文，依次从首页点击 Accordion、Typeset、New。计时从 pointerdown 到目标测试节点可见、字体就绪并经过两次 requestAnimationFrame，包含 Playwright 等待开销。各段中位数依次为 158 → 174 ms、158 → 509 ms、511 → 494 ms。Typeset 先加载了共享字体，因此最后一步不代表直接进入 Create 的耗时。

## 复跑和回归

按[复跑命令](project-performance-benchmark.md#复跑)分别构建 `4cc5841` 和当前代码，使用当前版本的比较脚本。以下检查验证逐页导航、Accordion 的 TSX 示例显示和收起、返回导航、模块复用、字体选择以及滚动后代码高亮。

```bash
scripts/docs-web.sh
python3 scripts/ui-baseline/web_chunks.py --site dist/nsh-foundation --chromium "$CHROMIUM" --all-articles
```

7 条路由、两种视口共 14 对浅色首屏截图。字体就绪后等待 550 ms，13 对没有单通道偏差超过 2/255 的像素，桌面首页有 1,272 个。将两版首页的等待时间延长到 1.5 秒复拍后逐像素一致。258 项 Rust 测试和 TSX 检查通过。

## 2026-12-13 五端增量复测

本轮以本文开头的分包版为起点。主 Wasm 从 `nsh.3b2bce1f4c.wasm` 变为 `nsh.1864ea3fe7.wasm`。以下数据使用本地构建，未测线上 CDN。

### 资源和网络

- 五端共用的 docs 资源清单去掉了 349,910 B 的 favicon 原图和 50,259 B 的 Hugeicons URI 文件。打包器仍从 nsh.json 生成网站图标，Create 仍使用编译进 Rust 的图标，许可证保留。
- Android、iOS 的注册资源从 3,863,733 B 减到 3,463,564 B。Linux 和 Windows 增加 2,503 B 的托盘图标后各为 3,466,067 B，保留 27 款本地字体。Web 注册资源为 1,881,992 B，含两款基础字体，其余字体由 TSX 按需加载。以上均为原始文件字节，未计入可执行文件、签名或压缩。
- 在 Accordion 首个示例中切至 TSX，等待语法数据加载，再点击 Run example。到示例出现时，gzip 回放的新增响应体合计从 46,032 B（4 个请求）降到 1,112 B（2 个请求）。这两个请求分别加载索引和 Accordion 示例，存在先后依赖。再次运行复用模块。首次运行 Basic 变体时才取共享变体包。统计使用本地响应的 Content-Length，包含 Worker 请求，不含 HTTP 头。
- Web 全部 Wasm 的 gzip 合计从 5,209,842 B 变成 5,210,092 B。此次按需导入主要减少首次运行独立示例时的下载，主 Wasm 的 gzip 大小基本不变。

### 原生构建与验证

通过 `scripts/docs-web.sh package --target <平台>` 在对应构建机打包。Android、iOS 和 iOS Simulator 的 runner 默认使用 opt-level=s，Linux 和 Windows 保持 3。沿用 NSH 0.9.0 的 fat LTO、单 codegen unit 和 strip。已有的 CARGO_PROFILE_RUNNER_OPT_LEVEL 优先。Web 使用 NSH 独立的 web profile。直接运行 nsh 不经过该脚本。

五端代码块折叠时只高亮可见行，同色相邻片段合并为一个文本节点。Linux 主机上的 NSH Headless 测试通过 Headless::start 和 windowed_root 分别设置四种原生 OS，从搜索菜单打开 Code Block，确认 Show More 折叠与展开复制一致，期间引擎 HTTP 请求均为 0。测试日志记录主机耗时。这里没有测量设备 FPS、系统网络、签名安装包大小或 GPU 功耗。移动端编译选项的收益仍需在同一设备分别用 3 和 s 打包实测。

```bash
cargo test -p docs --test routing packaged_assets -- --nocapture
cargo test -p docs --test code_block folded_code -- --nocapture
scripts/docs-web.sh
python3 scripts/ui-baseline/web_chunks.py --site dist/nsh-foundation --chromium "$CHROMIUM" --all-articles
python3 scripts/ui-baseline/project_perf.py --site dist/nsh-foundation --chromium "$CHROMIUM" \
  --case home --case accordion --trials 3 --out target/after.json
python3 scripts/ui-baseline/project_perf_compare.py target/before.json target/after.json
```

用同一命令测上一版并将输出路径改为 target/before.json。手机为 Chromium 触屏模拟。每个场景使用三个全新上下文，表中为中位数。

Chromium 151.0.7922.34 · gzip · unthrottled · Linux-6.18.64-x86_64-with-glibc2.41

| Artifact | Before | After |
| --- | ---: | ---: |
| Static directory | 70,075,288 B | 69,586,473 B |
| Main Wasm (identity) | 10,714,840 B | 10,714,555 B |
| Main Wasm (gzip) | 3,652,570 B | 3,652,631 B |
| Main Wasm (br) | 2,515,442 B | 2,513,756 B |

| Profile | Route | Activity | First view ms | Client MB | Loaded Wasm MB | Fonts MB | V8 heap MB | Wasm linear MB | FPS | p95 frame ms |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| desktop | home | scroll | 767 → 652 | 3.85 → 3.85 | 3.65 → 3.65 | 0.05 → 0.05 | 6.48 → 6.55 | 23.20 → 23.20 | 54.59 → 55.54 | 16.8 → 16.7 |
| desktop | accordion | scroll | 643 → 661 | 3.86 → 3.86 | 3.66 → 3.66 | 0.05 → 0.05 | 5.81 → 5.85 | 23.00 → 23.00 | 59.57 → 60.00 | 16.8 → 16.7 |
| phone | home | scroll | 552 → 632 | 3.85 → 3.85 | 3.65 → 3.65 | 0.05 → 0.05 | 6.78 → 6.78 | 21.63 → 21.63 | 60.00 → 60.00 | 16.7 → 16.8 |
| phone | accordion | scroll | 677 → 604 | 3.86 → 3.86 | 3.66 → 3.66 | 0.05 → 0.05 | 6.98 → 6.93 | 21.76 → 21.76 | 60.00 → 60.01 | 16.8 → 16.8 |

首轮手机首页就绪时间增加 80 ms。为检查顺序偏差，在同一 Chromium 进程交替以旧版先、新版先的顺序复测，每次调用 project_perf.trial 创建独立上下文，配置为 phone、home、gzip、不限速。旧版 6 次为 929、593、720、555、571、549 ms，新版为 668、734、534、544、577、583 ms。中位数 582 → 580 ms，未复现首轮差距。现有数据不足以说明首页稳定提速。
