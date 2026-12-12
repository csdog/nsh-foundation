# nsh-foundation Web 性能 benchmark

2026-12-12。基准为线上 Sites v125 对应的 GitHub `17049ca`，主运行时为 `nsh.4b8c71514f.wasm`。优化版为本工作树，主运行时为 `nsh.43fbcb9126.wasm`。使用 Native Shell 0.9.0 和 Rust 1.100.1 构建 release Web 产物。

## 改动与结果

- 将 27 个共享字体转为 WOFF2。逐文件比对解码后的 SFNT 表，除封装相关的 `head` 外逐表一致，`unitsPerEm` 一致。保留所有字体及其原有许可证。
- Create 使用独立的响应式图标来源，图标库切换时复用已挂载的预览元素。更细的悬停、移开和提交节点计数在 [Create 交互 benchmark](create-performance-benchmark.md)。
- 测了 7 条路由，2 种视口，每个版本每个场景 3 次，共 84 次冷上下文采样。所有路由与视口组合的首屏下载量都减少约 1.42 MB。常规滚动维持在约 60 FPS。Create 的桌面悬停与手机触屏切换分别达到 48.67 和 58.14 FPS。

## 发布体积

MB 为十进制。静态目录加总所有发布文件，包含预压缩副本、文档、registry、starter 下载。

| 指标 | 基准 | 优化 |
| --- | ---: | ---: |
| 静态发布目录 | 67,719,151 B | 66,436,057 B |
| 共享字体 | 3,155,124 B | 1,630,972 B |
| 主 Wasm 原始 | 19,470,799 B | 19,708,563 B |
| 主 Wasm gzip | 4,791,816 B | 4,899,100 B |
| 主 Wasm Brotli | 3,162,695 B | 3,231,269 B |

静态目录减少 1.28 MB（1.9%），字体减少 1.52 MB（48.3%），主 Wasm gzip 增加 0.11 MB。端到端下载量见下表。线上 v125 的主 Wasm 普通请求使用 gzip，实际响应约 4.86 MB。下表复跑使用回环 HTTP，以打包时的 gzip 文件复现压缩传输。线上托管设置在本次未修改。

## 客户端与交互

Chromium Headless Shell 151.0.7922.34，Linux x86_64，5 个可用 CPU，Intel Xeon Platinum 8573C。桌面 1440 × 1000，手机模拟 390 × 844，DPR 1。实际顺序为先跑优化产物，再跑基准产物。每种场景所列值均取 3 轮中位数。

客户端 MB 是导航 HTML 加上首屏就绪后 450 ms 内完成的子资源的 `encodedBodySize`。原始 JSON 也保留含协议估算开销的 `transferSize`、按资源的字体字节、每轮帧间隔、V8 已用堆和导出的 Wasm 线性内存。内存为浏览器快照，包含待回收对象和 Wasm 已分配容量。

| 视口 | 路由 | 首屏下载 MB 前 → 后 | 交互 FPS 前 → 后 | p95 帧间隔 ms 前 → 后 |
| --- | --- | ---: | ---: | ---: |
| 桌面 | 首页 | 8.91 → 7.49 | 60.00 → 60.00 | 16.8 → 16.8 |
| 桌面 | Accordion | 8.91 → 7.49 | 60.00 → 60.00 | 16.7 → 16.7 |
| 桌面 | Carousel | 8.91 → 7.49 | 60.00 → 60.00 | 16.7 → 16.8 |
| 桌面 | Blocks | 8.09 → 6.68 | 59.12 → 59.54 | 16.8 → 16.7 |
| 桌面 | Charts | 8.07 → 6.66 | 60.00 → 60.00 | 16.8 → 16.7 |
| 桌面 | Typeset | 8.07 → 6.66 | 60.00 → 60.00 | 16.8 → 16.7 |
| 桌面 | Create | 8.07 → 6.66 | 16.34 → 48.67 | 166.7 → 33.4 |
| 手机 | 首页 | 8.91 → 7.49 | 60.00 → 60.01 | 16.8 → 16.7 |
| 手机 | Accordion | 8.91 → 7.49 | 60.00 → 60.00 | 16.8 → 16.8 |
| 手机 | Carousel | 8.91 → 7.49 | 60.00 → 60.00 | 16.8 → 16.8 |
| 手机 | Blocks | 8.12 → 6.70 | 60.01 → 60.00 | 16.8 → 16.8 |
| 手机 | Charts | 8.07 → 6.66 | 60.00 → 60.00 | 16.7 → 16.7 |
| 手机 | Typeset | 8.07 → 6.66 | 60.00 → 60.00 | 16.7 → 16.7 |
| 手机 | Create | 8.07 → 6.66 | 48.14 → 58.14 | 66.6 → 16.8 |

普通路由用真实 wheel 或触屏滑动，断言滚动容器移动。Create 的桌面场景在 Hugeicons 和 Tabler 之间反复悬停，手机场景实际点击选中 Hugeicons 和 Lucide。FPS 来自 Chromium 的 `requestAnimationFrame` 间隔，包含动作期间的页面调度。手机数据来自 Chromium 触屏模拟。

无限速环回的首屏就绪时间有升有降。例如桌面首页 1,234 → 1,123 ms，桌面 Create 1,020 → 1,247 ms，手机首页 1,021 → 1,156 ms。首屏 V8 已用堆整体接近，桌面 Carousel 此轮由 5.30 MB 到 6.12 MB，手机 Blocks 的首屏 Wasm 线性内存由 21.17 MB 到 22.15 MB。报告保留逐路由和逐轮数据。

### 受限网络

使用 Chromium CDP 限制下载至 10 Mbps，并加 40 ms 延迟。手机视口的首页和 Create 各跑 3 轮，先基准、再优化。这组数据的首屏时间更接近传输受限的场景。

| 路由 | 首屏就绪时间前 → 后 | 减少 |
| --- | ---: | ---: |
| 首页 | 7,584 → 6,534 ms | 1,050 ms |
| Create | 7,998 → 6,838 ms | 1,160 ms |

## 复跑

准备两个由 `scripts/docs-web.sh` 生成的 Web 产物。基准工作树检出 `17049ca`。命令从包含 benchmark 脚本的工作树执行，依赖见 `scripts/ui-baseline/requirements.txt`。

```bash
export CHROMIUM=/absolute/path/to/chrome-headless-shell
export BASELINE_SITE=/absolute/path/to/baseline/dist/nsh-foundation
python3 scripts/ui-baseline/project_perf.py \
  --site dist/nsh-foundation --chromium "$CHROMIUM" --encoding gzip \
  --trials 3 --out /tmp/project-after.json
python3 scripts/ui-baseline/project_perf.py \
  --site "$BASELINE_SITE" --chromium "$CHROMIUM" --encoding gzip \
  --trials 3 --out /tmp/project-before.json
python3 scripts/ui-baseline/project_perf_compare.py \
  /tmp/project-before.json /tmp/project-after.json > /tmp/project-comparison.md
```

可用 `--case` 和 `--profile` 跑单项。HTTP 内容编码由 `--encoding identity|gzip|br` 指定。用 `--profile phone --case home --case create --download-mbps 10 --latency-ms 40` 可复跑受限网络场景。两个版本采用相同参数，性能采样期间串行运行并停止其他构建。

## 视觉验收

两个产物各截取上述 7 条路由的桌面和手机首屏，共 14 对。27 个字体的浏览器注册状态逐对相同，14 对截图中超出 2/255 单通道容差的像素数为 0。

优化版通过 `cargo test --locked --workspace` 的 258 项测试、release Web 构建和 `create_preview_regression.py` 的桌面及手机交互回归。
