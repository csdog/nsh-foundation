# NSH 0.10.0 Web 性能复测

对照组和实验组都用 NSH 0.10.0。两者分别以 App.tsx 和 Rust App 启动。线上 v146 仅用于核对交付方式，不参与路由 A/B。

## 第三轮示例注册、高亮和搜索

本轮基线为主站 `401b1cc40a`。比较同一套页面和同一版本的 NSH，数字只计主 Wasm 文件，未计图片、字体、JS 和延迟下载。q8 与 q11 均对同一份 Wasm 压缩，解压后核对原文件。

| 主 Wasm 字节 | 修改前 | 仅展开示例注册 | 再拆出高亮和搜索 |
| --- | ---: | ---: | ---: |
| 原文件 | 8,234,008 | 6,327,900 | 5,206,152 |
| gzip | 2,937,048 | 2,271,182 | 1,887,183 |
| Brotli q8 | 2,351,476 | 1,867,624 | 1,580,067 |
| Brotli q11 | 2,029,314 | 1,621,257 | 1,373,734 |

### 主包里保留了什么

- `native_examples::register` 过去把整批示例绑在一次调用上。现在由示例表把每项注册直接展开在 `#[native_module]` 中。NSH 能从 Rust 主站移除未用的 TSX 入口，独立 TSX 应用仍使用同一张表。仅此一步，主包中能归到 `components` 的函数体从 407,460 降至 148,013 字节。最终仍有 144,601 字节，包括首页用到的 Drawer、Tabs、Button、代码块界面和多页共享的函数。NSH 0.10 的拆分器对小于 32 KiB 的共享叶子模块有合并策略。
- 示例注册展开后，`regex` 系列仍占 356,918 字节。代码块直接调用 Syntect，依赖链为 `syntect → fancy-regex → regex-automata`。原先只延迟下载语法数据。现在文档用 `CodeBlockContent::lazy`，可见时才构造 `CodeBlockHighlighter`，通过信号把着色函数交给文本视图。纯文本和 ANSI 不需要这个入口。普通 `CodeBlockContent::new` 仍可独立使用。
- 最终以首个 crate 名称归类时，主包未再识别到归于 `regex*`、`fancy_regex`、`aho_corasick` 或 `syntect` 的独立函数体。仍有 3 个标准库泛型符号提到 `regex_automata`，共 587 字节。另有 797,912 字节的函数体无法唯一匹配，不能据此断言所有正则代码都已移出。
- `nsh-base` 的 Markdown 文本视图也使用正则。文档中的调用位于 Bubble 和 Code Block 示例，二者已有共享分包。搜索使用 `nsh-base` 的字符串 `contains` 匹配。首页和 Blocks 仅保留搜索触发器及快捷键，首次打开才加载 `WebSearch` 与 Command 共享的代码。

### 首次交互成本

Chromium 桌面窗口从首页开始，按顺序打开搜索、按 Escape、滚动到 Usage 代码、进入 Bubble 再进入 Code Block。仅统计各步新增的 Wasm 与语法数据的 Brotli 字节。模块命中缓存时不重复计费。

| 步骤 | 修改前 | 修改后 |
| --- | ---: | ---: |
| 首页 | 2,029,314 | 1,373,734 |
| 首次打开搜索 | 0 | 38,271 |
| 首次高亮，含 812,940 字节语法数据 | 812,940 | 1,102,575 |
| Bubble，含两页共享模块 | 441,433 | 446,151 |
| Code Block | 21,058 | 21,925 |

`scripts/docs-web.sh` 的完整本地构建默认为 q11。开发使用 `scripts/docs-web.sh --dev`，CI 测试默认 q8。发布使用 `scripts/docs-web.sh --release`，在 CI 中也会执行 q11。兼容开关 `NSH_WEB_BROTLI_11=0|1` 优先级最高。仅主站和独立示例的主 Wasm 额外压缩，分包沿用 NSH 默认值。浏览器能否收到 Brotli 取决于托管层的内容协商。

主包 q11 相比修改前少了 655,580 字节（32.3%）。按上述顺序把五步都走完，累计从 3,304,745 降至 2,982,656 字节（减少 9.7%）。独立 TSX 应用不计在这五步内，其主 Wasm q11 为 1,689,945 字节。最终构建对主站和独立示例执行 q11 各耗时约 15 秒和 17 秒。

复测时分别对两个版本的构建目录运行以下命令，读取浏览器 Resource Timing 的 `encodedBodySize`。不带 `--measure-features` 可执行下文的完整交互回归。

```sh
python3 scripts/ui-baseline/web_chunks.py --site dist/nsh-foundation --encoding br --measure-features
```

## 第二轮分包与压缩协商

Rust 主站 `4ec430a520` 的路由表为 Blocks 和 Charts 各声明一个独立入口，与 65 篇文章、Create 和 Typeset 合计 69 个按需入口。宏同时生成注册和按名称创建组件的代码。NSH 在打包时自动计算可单独加载的依赖。主程序直接调用的函数和共享依赖仍可能留在主包中。

| 主 Wasm 字节 | 拆分前 839d63ee51 | 拆分后 4ec430a520 |
| --- | ---: | ---: |
| 原文件 | 9,723,345 | 8,233,846 |
| gzip | 3,343,541 | 2,937,005 |
| Brotli q8 | 2,647,417 | 2,349,140 |
| Brotli q11 | 2,283,841 | 2,028,973 |

桌面与手机宽度下，首页没有请求这两个模块。首次进入 Blocks 和 Charts 分别加载 175,191 和 176,405 字节的 Brotli 模块。独立预览和再次进入复用已加载的模块。两个数字只计算对应页面的分包，未包含额外资源。

用 Caddy 2.11.2 验证自托管。普通浏览器请求和仅支持 br 的请求均返回 q11 副本，禁用 br 后返回 gzip，identity 返回原文件。四种响应均带 `Vary: Accept-Encoding` 和正确的 Wasm MIME 类型，并逐字节对照了构建文件。q11 只处理主站和示例应用的主 Wasm，分别耗时约 29 和 32 秒。

```sh
scripts/docs-web.sh --release
caddy run --config deploy/Caddyfile
# 在另一个终端中执行
python3 scripts/ui-baseline/check_web_encoding.py http://127.0.0.1:8080
python3 scripts/ui-baseline/web_chunks.py --site dist/nsh-foundation --encoding br --all-articles
```

Sites v146 复测仍返回 gzip，静态站点不会执行 Caddy 配置。以下首屏和内存数据均保留自第一轮测试。

## 第一轮路由和主包

Rust 表生成 65 个按需文章入口，另有 Create、Typeset。Drawer 首页、Blocks、Charts 和 Installation 随主包加载。TSX 示例仍可运行，首次运行单独下载约 2.84 MB。[完整发布目录和七页冷加载对比](rust-routing-benchmark.md)中也列出了这个成本。

| 主 Wasm 指标 | TSX 路由 babf2a14d0 | Rust 路由 839d63ee51 |
| --- | ---: | ---: |
| 原始字节 | 11,866,468 | 9,723,345 |
| 代码段 | 9,513,757 | 7,658,237 |
| 数据段 | 2,234,110 | 1,961,178 |
| 定义的函数数 | 32,002 | 26,849 |
| gzip 字节 | 4,048,101 | 3,343,541 |
| Brotli q8 字节 | 3,250,711 | 2,647,417 |
| Brotli q9 字节 | 3,213,076 | 2,617,421 |
| Brotli q11 字节 | 2,800,790 | 2,283,841 |

主包从 11.32 MiB 降至 9.27 MiB。减少的 2,143,123 字节中，86.6% 来自代码段。表中代码段和数据段取自发布文件的 section payload，另有导入、导出、类型、表和段头等开销。

### 函数归属估算

发布文件已经移除符号。工具将函数操作码序列与拆包前的链接符号匹配，忽略重定位时可能变化的操作数。仅在源文件中唯一匹配时按符号中出现的第一个 crate 分组。覆盖约 79% 的函数体字节。旧版用同配置重新生成的链接文件，其发布包为 11,863,699 字节（76386ec646），比原版小 2,769 字节。表中体积始终取原发布文件，重建文件仅用来找名字。泛型、内联、操作数差异和不同构建路径都会影响归属。

| 主要分组，未压缩函数体字节 | TSX 路由 | Rust 路由 |
| --- | ---: | ---: |
| nsh_core | 2,811,219 | 2,631,360 |
| Rust std、core、alloc、hashbrown | 847,317 | 720,193 |
| naga 着色器处理 | 581,899 | 0 |
| docs 其余部分 | 486,501 | 171,271 |
| components | 426,519 | 414,424 |
| nsh_base | 418,349 | 413,840 |
| nsh_platform_web | 357,636 | 124,424 |
| regex 系列 | 353,452 | 356,918 |
| Blocks | 223,714 | 289,282 |
| Charts | 111,266 | 106,361 |
| 多个候选，未分配 | 2,028,604 | 1,611,302 |

naga 的 0 表示没有唯一匹配以它为首个 crate 的函数，仍能看到少量关联的 Rust 析构符号。主包减少量不能直接当作 TSX 解释器的体积。当时选定的拆分对象是 Blocks 的 page、live_preview 和 Charts 的 chart_examples。这三个函数体分别占 71,556、60,077 和 50,597 字节。实际重新打包结果见第二轮。

## 线上交付与 Brotli

对已登录的 nsh-foundation.r8smtvbm6v.chatgpt.site v146 发起 GET，记录解码前响应体大小。以下各行使用相同主包 `nsh.5326c291ab.wasm`，最后一行请求预压缩副本。

| Accept-Encoding | Content-Encoding | 字节 |
| --- | --- | ---: |
| gzip, deflate, br, zstd | gzip | 3,712,286 |
| br, gzip | gzip | 3,713,296 |
| br | 无 | 10,774,593 |
| identity | 无 | 10,774,593 |
| identity，直接请求 .wasm.br | 无 | 2,525,693 |

响应为 `Cache-Control: public, max-age=0, must-revalidate`，未观察到 `Vary: Accept-Encoding`。预压缩副本解码后与主包逐字节相同，大小与本地 q11 一致。仅凭大小不能断言服务端采用的参数。该副本缺少 Content-Encoding，不能直接替换 Wasm URL。

先让支持内容协商的托管层对原 URL 返回正确的 `Content-Encoding: br`、`Content-Type: application/wasm` 和 `Vary: Accept-Encoding`，并保留 gzip、原文件回退。确认实际传输命中后，再考虑只对发布产物使用 q11。此次未变更托管配置。NSH 0.10 默认 q8，使用 brotli 9.1.6 和 24 位窗口复算，两版本 q8 与构建副本逐字节相同。Rust 版 q11 相对 q8 再省 363,576 字节（13.7%），单次压缩约 28 秒，q8 约 2.5 秒。计时受并发编译影响，仅供估算。

## ContextMenu Preview

[上游 #5233](https://github.com/longbridge/nsh/pull/5233) 修复了 Web 淡出过渡的保存和 iframe 重载。单独构建实验版本，在旧的临时动画层中强制 Web 走 shared_bounds，再与当前单 Overlay 方案比较。二者的视图层级也有差异，不能由此判定框架的所有共享动画都失效。

Chromium 桌面 1280×900 右键和触屏模拟 390×844 长按，实验版打开和关闭均只采到 174、300 px 两个宽度，未通过至少三个中间进度值的检查。桌面录屏中菜单有淡入，卡片直接跳至终态。当前单 Overlay 的 Preview 用 animated_value 插值，桌面开合分别有 17、12 个不同的取整宽度，触屏为 17、14 个。另测 320×568 减少动态效果，卡片宽度固定为 272 px。保留当前实现。

## 冷启动、切页和内存

Chromium 156.0.8078.79，1440×1000，localhost，使用构建的 gzip 副本。两版交替，分别创建五个全新浏览器上下文，禁用 Service Worker，取中位数。同一浏览器进程会复用部分系统资源。未模拟公网延迟或带宽，不能据此预测线上绝对用时。

| 毫秒 | TSX 路由 | Rust 路由 |
| --- | ---: | ---: |
| 首次内容绘制 FCP | 816 | 824 |
| 首页正文就绪 | 6,941.7 | 2,455.6 |
| 首次切到 Accordion | 167.6 | 168.3 |
| 首次切到 Carousel | 172.5 | 188.7 |
| 再次切到 Accordion | 67.0 | 63.5 |
| 再次切到 Carousel | 77.6 | 77.2 |

FCP 可以是启动画面。首页正文就绪从导航开始计时，等到 Drawer 文档容器有高度、有文字且启动画面移除，再等一个动画帧。首次切页按首页 → Accordion → Carousel 的顺序，从侧栏 pointerdown 到目标容器满足同一条件。重复切页取另一上下文各 100 次的中位数。首页正文就绪时间缩短 64.6%。FCP 和切页没有一致提速，首次 Carousel 慢了 16.2 ms，两组样本有重叠，尚不能认定为稳定回归。

首次进入两个页面后记录起点。每往返十次等待 500 ms 并通过 CDP 强制 GC，最后再空闲 15 秒和 GC。下表为 100 次往返的结果。Wasm 统计可观测的导出线性内存容量，JS 统计堆已用量，两者均不能代表进程常驻内存。

| 指标 | TSX 起点 → 结束 → 空闲 | Rust 起点 → 结束 → 空闲 |
| --- | --- | --- |
| Wasm MiB | 24.56 → 66.94 → 66.94 | 21.94 → 23.06 → 23.06 |
| JS MiB | 6.35 → 10.90 → 6.95 | 4.65 → 5.36 → 5.37 |
| DOM 节点 | 1,978 → 13,137 → 1,321 | 1,311 → 1,311 → 1,311 |
| 事件监听器 | 935 → 5,137 → 721 | 720 → 720 → 720 |

### 每版 2,000 次切页

另开上下文跑 1,000 次往返，每版约五分钟。下表按往返次数记录 Wasm 容量（MiB）。

| 路由 | 起点 | 250 | 500 | 750 | 1,000 | 空闲 15 秒 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| TSX | 24.56 | 68.56 | 72.81 | 74.88 | 76.94 | 76.94 |
| Rust | 21.94 | 23.06 | 24.00 | 24.00 | 24.75 | 24.75 |

空闲后，TSX 的 JS 堆为 7.36 MiB，DOM 节点回落至 1,321。Rust 的 JS 堆为 5.68 MiB，DOM 节点为 1,311。两版 Wasm 容量在最后 50 次往返内仍有增长。释放的空间可以在 Wasm 内部复用，线性内存通常不会缩小。仅凭此测试无法判定泄漏，也不能推断运行数小时后的上限。长测覆盖两个文档页，未启动独立的 TSX 示例应用。

## 复测

使用同一 NSH CLI 和 Rust 工具链，分别切到两份路由源码。每次打包后立即保存主站链接产物，避免独立示例构建覆盖它。示例命令中的 OUT 和 LINKED 请按实际构建目录设置，链接文件可在 Cargo target 下的 wasm32-unknown-unknown/web 目录找到。旧版和新版输出分别留在不同目录。

```sh
scripts/docs-web.sh package --target web --out dist -v
mkdir -p "$OUT"
cp "$LINKED" "$OUT/linked.wasm"
cp -R dist/nsh-foundation "$OUT/site"
cargo build --locked --release --manifest-path scripts/wasm-audit/Cargo.toml --target-dir /tmp/audit
audit=/tmp/audit/release/audit-wasm
"$audit" map "$OUT/linked.wasm" "$OUT"/site/nsh.*.wasm | c++filt -s rust > "$OUT/ops.txt"
python3 scripts/wasm-audit/summary.py < "$OUT/ops.txt"
"$audit" br "$OUT"/site/nsh.*.wasm
```

在新版工作树中使用已安装 Playwright 和 Chromium 的环境。BEFORE 和 AFTER 分别指向两个 OUT 目录。计时期间停止其他编译。

```sh
python3 scripts/ui-baseline/route_lifecycle.py --before "$BEFORE/site" --after "$AFTER/site" \
  --trials 5 --cycles 100 --encoding gzip --out lifecycle.json
python3 scripts/ui-baseline/route_lifecycle.py --before "$BEFORE/site" --after "$AFTER/site" --trials 1 --cycles 1000 --encoding gzip --out soak.json
python3 scripts/ui-baseline/context_menu_preview.py --chromium /usr/bin/chromium \
  --site "$AFTER/site" --output preview.json
```
