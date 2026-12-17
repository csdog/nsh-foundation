# Rust 路由与 Web 分包实测

以下是 Blocks 和 Charts 拆分前的两次构建。[后续分包与传输实测](wasm-performance-010.md#第二轮分包与压缩协商)。两次构建使用同一个 NSH 0.10.0 工作区，保留相同的 Carousel 和 Context Menu 修改。旧版由 App.tsx 动态导入各页，新版由 nsh.json 的 Rust App 启动。主 Wasm 的文件名分别为 `nsh.babf2a14d0.wasm` 和 `nsh.839d63ee51.wasm`。

## 冷启动

Chromium 156.0.8078.79 桌面，localhost，Brotli，独立浏览器上下文，每页三次取中位数。统计 HTML 和页面就绪后 450 ms 内完成的资源响应体，单位为字节。构建与采样有时间重叠，计时与 FPS 受机器负载影响，本次仅比较体积。

| 页面 | TSX 路由 | Rust 路由 | 变化 |
| --- | ---: | ---: | ---: |
| home | 3,466,989 | 2,832,884 | -18.29% |
| accordion | 3,473,785 | 2,840,581 | -18.23% |
| carousel | 3,473,980 | 2,842,933 | -18.16% |
| blocks | 3,514,069 | 2,879,964 | -18.04% |
| charts | 3,466,989 | 2,832,884 | -18.29% |
| typeset | 5,089,701 | 4,455,404 | -12.46% |
| create | 3,726,827 | 3,092,074 | -17.03% |

## 包体与交互成本

| 项目 | TSX 路由 | Rust 路由 |
| --- | ---: | ---: |
| 主 Wasm 原始字节 | 11,866,468 | 9,723,345 |
| 主 Wasm Brotli 字节 | 3,250,711 | 2,647,417 |
| 主站所有 Wasm 的 Brotli 字节 | 4,560,634 | 4,080,733 |
| 完整发布目录字节 | 73,108,820 | 92,736,128 |

完整目录含 HTML、资源、registry 和预压缩副本。新版其中 24,500,098 字节属于独立的 `/examples/`，包含 3,341,821 字节的 Brotli Wasm。主站与示例运行环境的 Wasm 合计为 7,422,554 字节。浏览文档和查看代码不会请求这个目录。

在 Accordion 的 TSX 标签点击 **Run example**，旧版已经加载 TSX 桥接代码，只需示例索引与入口，合计 1,075 字节。新版第一次执行会加载独立的 NSH 应用，在本次测试中额外请求 2,842,739 字节。这超过了单次冷启动节省的流量。该轮测试在隐藏示例时销毁框架。后续的[常驻播放器实验](tsx-player-benchmark.md)改为复用一个空闲实例。

## 实现和复测

- `apps/docs/src/docs_routes.in` 生成侧边栏、路径匹配和 Rust 组件表。宏在 `#[native_module]` 外展开，逐条注册。路由用 `ComponentElement::by_name` 创建目标组件。
- `scripts/docs-web.sh package --target web -v` 的按需加载列表应包含 65 个 WebArticle、WebDesigner、WebTypeset、WebBlocks 和 WebCharts。Drawer 首页和 Installation 仍位于主站主包。
- 发布使用无参数的完整脚本。单独打包主程序不会生成示例应用、额外字体和 registry。保留旧版构建到单独目录后，对两版分别执行同一条 project_perf 命令。浏览器验证脚本针对 Rust 路由版。

```sh
scripts/docs-web.sh
python3 scripts/ui-baseline/project_perf.py --site dist/nsh-foundation --encoding br --profile desktop --trials 3 --out /tmp/routes.json
python3 scripts/ui-baseline/web_chunks.py --site dist/nsh-foundation --encoding br --all-articles
python3 scripts/ui-baseline/web_recovery.py --site dist/nsh-foundation --chromium /usr/bin/chromium --output /tmp/routes-recovery
```

[主包拆解、线上内容协商、动画与长时间切页实测](wasm-performance-010.md)
