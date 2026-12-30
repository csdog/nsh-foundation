# Upstream issue tracker

## [longbridge/nsh#6538](https://github.com/longbridge/nsh/issues/6538) — Rust routes missing from TSX Web builds

**Closed upstream · Integrated with NSH 0.11.1**

[PR #6560](https://github.com/longbridge/nsh/pull/6560) closed the issue on
2026-12-17. [NSH 0.10.1](https://github.com/longbridge/nsh/releases/tag/v0.10.1)
contains both the [TSX part discovery](https://github.com/longbridge/nsh/blob/v0.10.1/crates/nsh-cli/src/web.rs)
and the [Web runtime loader](https://github.com/longbridge/nsh/blob/v0.10.1/crates/nsh-platform-web/src/lib.rs).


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

### Gallery integration

The [0.10 experiment](docs/tsx-player-benchmark.md) used a separate player.
With NSH 0.11.1 the [Web entry](apps/docs/web/Web.tsx) imports the Rust
gallery. Rust still creates each article by name. It passes the TSX slot
through the article with `fill`, so the inline example mounts in the same
runtime. Only the active example owns the slot.

Run `scripts/docs-web.sh --release`, then verify the resulting application.

```sh
python scripts/ui-baseline/web_chunks.py --site dist/nsh-foundation --encoding br --all-articles
python scripts/ui-baseline/tsx_examples.py
python scripts/ui-baseline/tsx_examples.py --width 390
python scripts/ui-baseline/web_recovery.py --output target/web-recovery
```
