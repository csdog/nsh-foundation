# NSH 0.10.0 的 TSX 示例加载实验

主站保留 Rust 入口。首次点击 TSX 的 **Run example** 才加载独立应用。浏览器执行编译后的 JS，示例的 NSH Wasm 实例与主站分开。隐藏时停止当前示例，保留一个可复用的播放器。播放器空闲时仍占用内存。

## 入口对照

| 入口 | 主 Wasm 原始字节 | Brotli q11 字节 | 运行结果 |
| --- | ---: | ---: | --- |
| Rust 入口和常驻播放器 | 8,234,008 | 2,029,314 | 65 个组件文章和 4 个独立页面入口 |
| 薄 TSX 入口 | 9,745,475 | 2,418,919 | 首页可运行 Drawer，Accordion 文章无法加载 |
| 薄 TSX 加显式动态导入 | 10,403,662 | 2,551,968 | 预加载后能打开 Accordion 和 Carousel，内联示例未通过验收 |

均使用同一版 CLI，主包大小不包含其他静态资源、按需模块或示例应用。两组 TSX 实验在隔离目录完成。第一组只用 TSX 挂载 WebGallery、转发示例选择事件和放置示例插槽，页面仍由 Rust 的 by_name 创建。首页的 Drawer 成功打开并关闭。打包时没有生成 WebArticle 分包，导航时出现 “no UI set the app links registers WebArticleAccordion”。[0.10 的 GatePlan](https://github.com/longbridge/nsh/blob/v0.10.0/crates/nsh-cli/src/web.rs#L1274) 仅为 Rust 根入口启用 Rust 应用的自动分包分析。

第二组为 69 个入口生成显式 TSX 动态导入，用测试事件在导航前加载对应模块。这验证了指定模块能加载，未实现完整的自动路由同步。点击运行时，请求了 Accordion 示例索引和 JS 入口（合计 1,075 字节），但 TSX 面板没有显示预期的问答标题。仅收到脚本不足以证明示例渲染正常。

## 播放器实现

- [主站 host](../apps/docs/web/host.js) 在示例槽位完成布局后创建 iframe。Rust 销毁槽位时发出 releaseExample，主站用 moveBefore 将已就绪的 iframe 移到隐藏位置。普通 appendChild 会重建 iframe 的浏览上下文。
- [示例 host](../apps/docs/web/examples/host.js) 取得 NSH 传入的 Player。隐藏时调用 reset，复用时使用打包器生成的入口、权限和分包映射调用 runModule。切换目标由槽位的示例 ID 决定。JS 模块会重新执行，示例状态不继承。
- 同时运行的示例互相隔离，只保留一个空闲实例。浏览器缺少 moveBefore 或初始化尚未完成时直接销毁。首次执行仍下载第二套 NSH Wasm，切换到其他变体也可能需要新的分包。

## 可重复对照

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
