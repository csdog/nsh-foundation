# NSH 0.10 Web 资源与依赖审计

基于提交 `38ef238`。CLI 为 NSH 0.10.0（138a434），使用发布构建，主站和播放器的主 Wasm 都启用 Brotli q11。这里只测量本地 Web 产物，不包含原生安装包或线上代理的压缩与缓存策略。

## 冷启动

每条路由都在独立的 Chromium 上下文中打开，视口为 1440 × 1000。目标元素可见且当前字体就绪后再观察 1.2 秒。统计本地同源 HTTP 200 的 Content-Length，不含协议头或 TLS 开销。服务器优先返回可用的 Brotli 文件。

| 入口 | 响应数 | 总字节 | 其中 Wasm | 可选字体数 | 可选字体字节 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 首页 Drawer | 14 | 2,669,545 | 1,667,222 | 0 | 0 |
| Accordion | 11 | 1,580,789 | 1,391,406 | 0 | 0 |
| Carousel | 11 | 1,602,617 | 1,413,234 | 0 | 0 |
| Blocks | 38 | 2,421,613 | 2,185,150 | 0 | 0 |
| Charts | 22 | 1,957,585 | 1,768,202 | 0 | 0 |
| Typeset | 40 | 3,246,509 | 1,475,554 | 25 | 1,581,572 |
| Create | 30 | 2,162,109 | 1,933,194 | 1 | 39,532 |

所有入口都请求 Geist 和 Geist Mono，合计 49,400 字节，已计入总量。Splash 随带哈希的 Web 宿主模块加载，整个模块压缩后为 7,245 字节，未单独请求 splash.js 和 splash.css。以上入口未下载 Registry 或 starter。

## 交互增量

- 首页的冷启动已包含高亮模块和语法数据。Accordion 在打开 TSX 标签时才增加 1,102,425 字节，其中语法数据占 812,940 字节。
- Accordion 首次点击 Run example 增加 1,927,614 字节，含播放器主 Wasm 1,690,230 字节。iframe 还从独立路径请求两款基础字体。播放器总量不能直接当作可消除的重复下载。
- Create 默认只请求 Inter 作为可选字体。用鼠标选择 Lora 时，悬停路径还触发 Roboto、Outfit 和 Montserrat。四款共 150,304 字节，Lora 占 33,308 字节。随后选择 Roboto 和 Hugeicons 均未增加同源请求。指针路径会影响结果。
- 独立交互测试使用 Resource Timing，只统计 Wasm 和语法数据。首页、搜索、滚到代码高亮区域的三个阶段合计 2,518,325 字节。语法数据在阶段切换时可能仍在下载。随后进入 Bubble 增加 443,091 字节，进入 Code Block 增加 22,823 字节。这组测试与冷启动表有重叠。

## 部署目录与依赖

排除 .br 和 .gz 副本后，目录共 867 个文件、74,439,166 字节。主站根目录 114 个 Wasm 共 20,396,525 字节，播放器 108 个 Wasm 共 12,035,798 字节。主站主 Wasm 原始大小为 5,230,831 字节，Brotli 压缩后为 1,377,737 字节。

Registry 目录有 89 个 JSON，共 18,743,903 字节。starters 目录有 44 个 ZIP，共 10,297,556 字节。主站和播放器 assets 下有 113 对相对路径与内容均相同的文件，单份共 1,916,767 字节。部署去重能节省的空间和冷启动时能节省的传输量需要分开计算。

docs 在 wasm32-unknown-unknown 下有 11 个直接普通依赖，按包版本去重含自身 188 项。regex 经 nsh-base 引入。依赖树不能说明哪些代码进入了主包，函数归属需另做[符号分析](wasm-performance-010.md)。

## 后续优化

1. [Typeset 挂载](../apps/docs/src/docs.rs#L367)会请求全部预览字体。优先评估按可见样例加载，验证滚动和公式排版。
2. 检查首页代码块进入视口的时机，评估能否推迟高亮与语法数据下载。
3. 评估 [Create 字体预览](../apps/docs/src/docs/create/mod.rs#L763)快速划过选项时的请求，以及[复用 TSX 运行时](../issue-track.md)的可行性。

## 复测

在仓库根目录准备 NSH 0.10.0、Python Playwright 和 Chromium。脚本打印各步骤请求路径、字节数、目录清单和重复资源统计。

```sh
scripts/docs-web.sh --release
python3 -B scripts/ui-baseline/asset_audit.py
cargo tree --locked -p docs --target wasm32-unknown-unknown -e normal --depth 1
cargo tree --locked -p docs --target wasm32-unknown-unknown -e normal --prefix none --no-dedupe | sort -u | wc -l
cargo tree --locked -p docs --target wasm32-unknown-unknown -e normal -i regex
```
