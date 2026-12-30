# TSX 示例运行时对比

## NSH 0.11.1 共享运行时

[Web 入口](../apps/docs/web/Web.tsx)挂载 Rust 路由，按需导入示例，并通过插槽在当前卡片内运行。启动另一个示例会卸载前一个示例。原生应用仍以 Rust App 为入口。上游支持情况见 [Issue 跟踪](../issue-track.md#gallery-integration)。

与同版本双运行时对比，Accordion 从冷访问到首次运行示例的传输量减少 35.9%。只看文档时，首屏多传 310 KB，桌面首屏中位数减少 74 ms，手机尺寸增加 69 ms。两组冷启动样本的范围均有重叠，不能据此断言首屏一定加快。

Splash 首帧立即绘制，最多 36 万像素。前 600 ms 仅在交互时重绘，加载较久才自动播放波纹。界面就绪直接移除 Splash，无最短等待时间。在同一共享版桌面构建上，分别将自动播放延后 0、450 和 900 ms，各三次，首屏中位数依次为 1908、950 和 975 ms。正式方案取 600 ms，为加载留出余量。下表为正式参数的独立复测。

| 指标 | 双运行时 | 共享运行时 |
| --- | ---: | ---: |
| 主 Wasm，Brotli q11 | 1,825,617 B | 2,056,169 B |
| TSX 额外主 Wasm，Brotli q11 | 1,836,141 B | 0 B |
| 发布目录所有 Wasm 的 Brotli 文件合计 | 7,694,384 B | 5,327,937 B |
| Accordion 冷访问 | 2,038,052 B | 2,348,177 B |
| 打开 TSX 标签 | 815,114 B | 815,227 B |
| 首次运行示例 | 2,097,501 B | 8,200 B |
| 以上三个阶段合计 | 4,950,667 B | 3,171,604 B |
| 重开同一示例 | 47,869 B | 0 B |

| Chromium 窗口 | 冷访问可用，旧 → 新 | 首次运行，旧 → 新 | 重开，旧 → 新 |
| --- | ---: | ---: | ---: |
| 1440 × 1000 | 1288 → 1213 ms | 621 → 121 ms | 177 → 89 ms |
| 390 × 844 | 869 → 939 ms | 584 → 111 ms | 158 → 89 ms |

Linux Chromium 156.0.8078.79，本地 HTTP Brotli，交替测试五轮，取中位数。每轮新建浏览器上下文。冷访问从导航开始计时，到 Splash 移除且文章出现后的下一帧。运行计时从 Playwright 点击开始，到示例标题可见。分阶段字节取 CDP 同源已完成请求的 encodedDataLength，包含响应头。目录合计包含未访问的分包。手机尺寸使用桌面浏览器模拟，不能代表真机或公网速度。

保留双运行时版本的发布目录，将 BEFORE 设为其绝对路径。使用 scripts/docs-web.sh --release 构建。此次复测复用了发布构建的 Wasm 和示例，仅在副本中更新了 host.js、其哈希引用和预压缩文件。

```sh
for profile in desktop phone; do
  python scripts/ui-baseline/example_player_perf.py \
    --before "$BEFORE" --after dist/nsh-foundation \
    --profile "$profile" --trials 5 --out "/tmp/player-$profile.json"
done
```

## NSH 0.10.0 历史实验

主站保留 Rust 入口。首次点击 TSX 的 **Run example** 才加载独立应用。浏览器执行编译后的 JS，示例的 NSH Wasm 实例与主站分开。隐藏时停止当前示例，保留一个可复用的播放器。播放器空闲时仍占用内存。

### 入口对照

| 入口 | 主 Wasm 原始字节 | Brotli q11 字节 | 运行结果 |
| --- | ---: | ---: | --- |
| Rust 入口和常驻播放器 | 8,234,008 | 2,029,314 | 65 个组件文章和 4 个独立页面入口 |
| 薄 TSX 入口 | 9,745,475 | 2,418,919 | 首页可运行 Drawer，Accordion 文章无法加载 |
| 薄 TSX 加显式动态导入 | 10,403,662 | 2,551,968 | 预加载后能打开 Accordion 和 Carousel，内联示例未通过验收 |

均使用同一版 CLI，主包大小不包含其他静态资源、按需模块或示例应用。两组 TSX 实验在隔离目录完成。第一组只用 TSX 挂载 WebGallery、转发示例选择事件和放置示例插槽，页面仍由 Rust 的 by_name 创建。首页的 Drawer 成功打开并关闭。打包时没有生成 WebArticle 分包，导航时出现 “no UI set the app links registers WebArticleAccordion”。[0.10 的 GatePlan](https://github.com/longbridge/nsh/blob/v0.10.0/crates/nsh-cli/src/web.rs#L1274) 仅为 Rust 根入口启用 Rust 应用的自动分包分析。

第二组为 69 个入口生成显式 TSX 动态导入，用测试事件在导航前加载对应模块。这验证了指定模块能加载，未实现完整的自动路由同步。点击运行时，请求了 Accordion 示例索引和 JS 入口（合计 1,075 字节），但 TSX 面板没有显示预期的问答标题。仅收到脚本不足以证明示例渲染正常。

### 播放器实现

- [主站 host](https://github.com/csdog/nsh-foundation/blob/5b3e7180a2dfe55e587f77fc52625b39429e3b20/apps/docs/web/host.js) 在示例槽位完成布局后创建 iframe。Rust 销毁槽位时发出 releaseExample，主站用 moveBefore 将已就绪的 iframe 移到隐藏位置。普通 appendChild 会重建 iframe 的浏览上下文。
- [示例 host](https://github.com/csdog/nsh-foundation/blob/5b3e7180a2dfe55e587f77fc52625b39429e3b20/apps/docs/web/examples/host.js) 取得 NSH 传入的 Player。隐藏时调用 reset，复用时使用打包器生成的入口、权限和分包映射调用 runModule。切换目标由槽位的示例 ID 决定。JS 模块会重新执行，示例状态不继承。
- 同时运行的示例互相隔离，只保留一个空闲实例。浏览器缺少 moveBefore 或初始化尚未完成时直接销毁。首次执行仍下载第二套 NSH Wasm，切换到其他变体也可能需要新的分包。

### 可重复对照

保存改动前后分别用 `scripts/docs-web.sh --release` 生成的 dist/nsh-foundation 目录。使用相同 Chromium 串行交替运行两组，各五次，新上下文从 Accordion 文档开始。统计点击到实际标题可见的时间，并在其后 200 ms 内收集示例路径下的 CDP encodedDataLength，包含响应头。localhost 的缓存策略和网络条件与线上可能不同。

```sh
python3 scripts/ui-baseline/example_player_perf.py --before "$BEFORE" --after "$AFTER" --out player.json
python3 scripts/ui-baseline/web_chunks.py --site "$AFTER" --encoding br --all-articles
```

Chromium 156.0.8078.79 本地中位数，耗时单位为 ms，传输单位为字节。

| 操作 | 旧版耗时 | 复用耗时 | 旧版传输 | 复用传输 |
| --- | ---: | ---: | ---: | ---: |
| 首次运行 Accordion | 1,203 | 702 | 2,492,050 | 2,492,447 |
| 隐藏后再次打开 | 760 | 188 | 2,438,220 | 40,634 |
| 切换到 Basic | 815 | 297 | 3,113,336 | 715,639 |

首次执行没有可复用的实例，传输量基本相同，计时波动不能归因于复用。五轮重新打开均没有传输 Wasm，切换变体只需新增的 GalleryVariant 分包。旧版在该本地服务器上重新请求了示例主包，部署到具有长期缓存的服务器时实际节省的传输量会有所不同。
