# Create 图标切换 Web benchmark

2026-12-12。线上检查针对 Sites v125。浏览器对比使用 NSH 0.9.0 release Web 产物，基准为 GitHub `17049ca`，优化版为本次工作树。两个版本的主 Wasm 分别为 `nsh.4b8c71514f.wasm` 和 `nsh.a45ae1432d.wasm`。

## 线上 Wasm 压缩

向已发布的主 Wasm URL 发送授权 GET，以 HTTP 响应的 `Content-Encoding` 和 curl 收到的响应体字节数为准。

| Accept-Encoding | HTTP 状态 | Content-Encoding | 响应体 |
| --- | ---: | --- | ---: |
| `gzip, deflate, br, zstd` | 200 | `gzip` | 4,855,422 B |
| `br` | 200 | 无 | 19,470,799 B |
| `gzip` | 200 | `gzip` | 4,855,516 B |
| `identity` | 200 | 无 | 19,470,799 B |

正常协商命中 gzip。主 Wasm URL 的 `Content-Type` 为 `application/wasm`，`Cache-Control` 为 `public, max-age=0, must-revalidate`。包内 Brotli 副本为 3,162,695 B。若主 Wasm URL 能协商返回这份副本，相比实测 gzip 响应少传约 35%。本次对线上仅做读取。

## 预览 DOM trace

Chromium Headless Shell 151.0.7922.34，Linux x86_64，5 个可用 CPU，Intel Xeon Platinum 8573C。窗口固定 1440 × 1000，DPR 1。左侧 Icon Library 选择器使用默认 `Examples` 预览，初始图标库为 Lucide。每个版本跑 5 次，逐次新建浏览器上下文，两个版本顺序执行。

通过 `MutationObserver` 记录 `create-preview-viewport` 内的 DOM 变化。替换数为观测窗口结束时已经脱离该预览区的唯一 DOM 元素数。窗口从动作前开始，等到预期图标状态以及两个浏览器帧后结束。图标更新数统计发生 `src` 属性变化的唯一 `img` 元素，包含预览区域中滚动视口之外已挂载的元素。下表为中位数。测量单位是浏览器 DOM 元素。

| 动作 | 优化前替换元素 | 优化后替换元素 | 优化后更新的图片来源 |
| --- | ---: | ---: | ---: |
| 悬停 Hugeicons | 682 | 0 | 75 |
| 移开并恢复 Lucide | 682 | 0 | 75 |
| 点击已在预览的 Hugeicons | 1,984 | 0 | 0 |
| 方向键和 Enter 提交另一个库 | 682 | 0 | 75 |

实现让图标库使用独立的响应式值，每个已有 SVG 元素绑定自己的图片来源。样式、配色、布局等设计设置继续驱动预览的结构。提交已悬停的库时，图标来源已是目标值。

## 浏览器帧率

通过 `requestAnimationFrame` 采集间隔，单轮 FPS 为 1,000 除以该轮平均帧间隔。下表每格为五轮中位数。空闲和交替悬停各运行 40 步，步间等待 50 ms。切换场景重复 8 次键盘打开菜单、选择下一项、提交，帧率包含菜单交互。帧时间是这一个浏览器环境中的调度观测值。

| 场景 | FPS 前 → 后 | p95 帧间隔前 → 后 | 超过 25 ms 的帧间隔数前 → 后 |
| --- | ---: | ---: | ---: |
| 空闲 | 60.00 → 60.00 | 16.7 → 16.8 ms | 0 → 0 |
| Hugeicons / Tabler 交替悬停 | 17.88 → 52.02 | 150.0 → 33.3 ms | 55 → 19 |
| 键盘切换 | 37.58 → 49.26 | 100.0 → 33.4 ms | 29 → 19 |

## 包体与客户端

MB 以 1,000,000 B 计。静态目录体积包含预压缩副本、文档、registry 和起步项目。网络资源量使用回环 HTTP 服务的 Resource Timing，服务按 identity 传输。客户端资源合计包含首屏就绪后约 700 ms 内完成的子资源，不计 HTML 导航文档。线上主 Wasm 的实测压缩传输量见上表。

| 指标 | 优化前 | 优化后 |
| --- | ---: | ---: |
| 完整静态目录 | 67,719,151 B | 67,721,255 B |
| 主 Wasm 原始 | 19,470,799 B | 19,472,269 B |
| 主 Wasm gzip 文件 | 4,791,816 B | 4,793,158 B |
| 主 Wasm Brotli 文件 | 3,162,695 B | 3,162,036 B |
| 客户端已完成子资源总量（36 项，identity） | 22.957 MB | 22.958 MB |
| 首个预览图标可见（回环 HTTP，中位数） | 1,048 ms | 1,057 ms |
| 首屏 V8 已用堆 | 6.16 MB | 6.15 MB |
| 交互结束 V8 已用堆 | 19.78 MB | 11.63 MB |
| 首屏导出的 Wasm 线性内存 | 31.39 MB | 31.46 MB |
| 交互结束导出的 Wasm 线性内存 | 33.82 MB | 31.46 MB |
| 交互结束 CDP DOM 节点数 | 17,876 | 5,202 |
| 交互结束 document 当前元素数 | 2,330 | 2,330 |

V8 已用堆和 CDP DOM 节点数为当时采样，包含尚未回收的对象，未强制 GC。Wasm 线性内存来自实例导出的 `WebAssembly.Memory.buffer.byteLength`，包含已分配容量。以上内存指标不相加为浏览器进程总内存。首屏时间接近，优化收益主要出现在交互阶段。

## 复跑

在同一台机器准备两个 `scripts/docs-web.sh` 生成的 Web 产物，基准工作树固定到 `17049ca`。使用 Rust 1.100.1、NSH 0.9.0，安装 `scripts/ui-baseline/requirements.txt` 和 Playwright Chromium Headless Shell。以下命令都从包含 benchmark 脚本的工作树执行。

```bash
export CHROMIUM=/absolute/path/to/chrome-headless-shell
export BASELINE_SITE=/absolute/path/to/baseline/dist/nsh-foundation
python3 scripts/ui-baseline/create_perf.py \
  --site "$BASELINE_SITE" --chromium "$CHROMIUM" --trials 5 --out /tmp/create-before.json
python3 scripts/ui-baseline/create_perf.py \
  --site dist/nsh-foundation --chromium "$CHROMIUM" --trials 5 --out /tmp/create-after.json
```

JSON 记录每轮 DOM 计数、每帧间隔、资源和内存采样，并输出中位数。复跑期间避免同时构建或运行其他浏览器任务。功能回归用同一个优化产物运行 `scripts/ui-baseline/create_preview_regression.py`。

线上响应复查使用同一 URL 和 Sites 授权。若线上换版，先从站点 HTML 确定新的主 Wasm 路径。授权值从当前 Sites 会话获取并通过标准输入传给 curl。

```bash
SITE_WASM=https://nsh-foundation.r8smtvbm6v.chatgpt.site/nsh.4b8c71514f.wasm
read -rs NSH_SITES_BEARER
for encoding in 'gzip, deflate, br, zstd' br gzip identity; do
  printf 'OAI-Sites-Authorization: Bearer %s\n' "$NSH_SITES_BEARER" |
    curl -fsS -H @- -H "Accept-Encoding: $encoding" \
      -D - -o /dev/null -w 'body_bytes=%{size_download}\n' "$SITE_WASM"
done
unset NSH_SITES_BEARER
```
