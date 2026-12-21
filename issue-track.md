# Upstream issue tracker

## [longbridge/nsh#6538](https://github.com/longbridge/nsh/issues/6538) — Rust routes missing from TSX Web builds

**Closed upstream · Last checked 2026-12-21**

[PR #6560](https://github.com/longbridge/nsh/pull/6560) closed the issue on
2026-12-17. [NSH 0.10.1](https://github.com/longbridge/nsh/releases/tag/v0.10.1)
contains both the [TSX part discovery](https://github.com/longbridge/nsh/blob/v0.10.1/crates/nsh-cli/src/web.rs)
and the [Web runtime loader](https://github.com/longbridge/nsh/blob/v0.10.1/crates/nsh-platform-web/src/lib.rs).
The gallery still uses NSH 0.10.0. The integration checks below remain open.

### Impact on the gallery

With NSH 0.10.0, switching the Web entry to TSX leaves out Rust pages
that the [router](apps/docs/src/docs.rs) creates only through
`ComponentElement::by_name()`. Opening Accordion produces this warning.

```text
no UI set the app links registers WebArticleAccordion
```

The [upstream response](https://github.com/longbridge/nsh/issues/6538#issuecomment-7802392377)
confirms that the packager omits the page and the TSX runtime lacks the
loader for it. The upstream fix extends Rust reachability analysis to
components reached through JS imports and includes the loader when needed.

### Current workaround

Keep the Rust entry and run TSX examples in a separate, reusable iframe.
In the [TSX entry experiment](docs/tsx-player-benchmark.md), explicitly
preloading page modules enabled navigation to Accordion and Carousel.
The inline Accordion example still failed its visibility check. Track that
separately when evaluating the upstream fix.

### Verification after the fix

- [x] Record the upstream PR and the first NSH version containing the fix.
- [ ] Build with a TSX entry and the existing Rust router, without a duplicate JS route table.
- [ ] Confirm Accordion and Carousel load on first navigation and reopen without another download.
- [ ] Run the full route checks and compare initial Wasm transfer with the Rust entry.
- [ ] Verify that Accordion and Drawer TSX examples render and respond to input in the gallery runtime before removing the iframe.
