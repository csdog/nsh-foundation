# nsh-foundation

A Native Shell component library written in Rust. Every component page
opens with a demo that includes Rust, Rust RSX, and Native Shell TSX examples.
RSX snippets show the component tags or the Foundation builders embedded in
Rust expressions. Upstream React examples are available through the
**Base UI reference** link on each page.

For TSX, register the Foundation component bindings in your native module or
add `apps/docs` as a local native dependency to reuse the gallery demo
exports. Avatar, Drawer, Button, Badge, and Switch have direct TSX bindings.
[Gallery example exports](apps/docs/src/native_examples.rs)

Use the [acceptance SOP](AGENTS.md#acceptance-sop) for current work.
The original rollout is archived. [Component plan](archive/PLAN.md) · [Release history](archive/PROGRESS.md)

## Workspace

| Path | Responsibility |
| --- | --- |
| [crates/components](crates/components) | Reusable Rust components and standalone component tests. |
| [crates/foundation-core](crates/foundation-core) | Shared theme and UI primitives, re-exported through `components`. |
| [crates/highlight](crates/highlight) | Syntax highlighting and ANSI parsing for Code Block. |
| [crates/rsx-macro](crates/rsx-macro) | TSX-style `rsx!` procedural macro. |
| [apps/docs](apps/docs) | Native Shell `App` entry point, gallery layout, previews, demo assets, and gallery tests. |
| [vendors](vendors) | Upstream shadcn registry sources and third-party design references. |

To consume the components from another project, add `components` as a path dependency pointing to `crates/components`. Import components through `components`. The gallery starts at the Rust [App](apps/docs/src/lib.rs) selected by [nsh.json](nsh.json). The sidebar, route matching and lazy article factories share [docs_routes.in](apps/docs/src/docs_routes.in). Keep the Rust root when packaging the gallery so NSH 0.11 can split components constructed with `ComponentElement::by_name`. The root [App.tsx](App.tsx) is only an adapter for native test fixtures.

Component entry points live in `crates/components/src/<name>/<name>.rs`.
Keep TSX props, events, bindings and registration beside them in `<name>/<name>_tsx.rs`.
The shared `components::tsx` module in `component_tsx.rs` preserves existing imports.

Gallery assets in `apps/docs/assets` include example photos and avatars, Create
preview fonts, app/tray icons, and light/dark Blocks thumbnails for narrow
screens. The [Blocks notices](apps/docs/assets/blocks/LICENSE.txt) list their
sources. Keep test snapshots in the baseline repository. Use `nsh-icon` for
interface glyphs. The gallery pins the same fork as the Hugeicons starter so
all five icon sets share one Rust icon type.

## Build profiles

Use `cargo build --release` for optimized builds or `cargo build --profile release-fast`
for stripped dev builds. The latter inherits dev assertions and overflow checks.
For a parallel Rust frontend, install `rustup toolchain install nightly --profile minimal`
and run `scripts/cargo-parallel.sh build --profile release-fast`. It uses four
frontend threads per compiler process by default. Set `NSH_FRONTEND_THREADS` to
adjust this independently of Cargo's `-j`. Regular Cargo commands keep the pinned
stable compiler, where `--jobs-frontend` is unstable.

## Run

Use the [Native Shell CLI](https://nsh.dev/docs/installation/) v0.11.1, Rust with the `wasm32-unknown-unknown` target, and Clang for compiling the Web runtime's C dependencies.
If there is no release binary for your platform, install the pinned CLI with `cargo install --locked nsh-cli --version '=0.11.1'`.

```sh
rustup target add wasm32-unknown-unknown
scripts/docs-web.sh
```

The [Web entry](apps/docs/web/Web.tsx) mounts the Rust gallery and shares its Wasm runtime with the inline TSX examples. Rust routes are loaded by name. See the [cold start and TSX benchmark](docs/tsx-player-benchmark.md) for the download and startup tradeoffs. Clicking **Run example** imports the example index and selected module. Starting another TSX example closes the previous one. Native apps keep the Rust entry. The build also writes optional preview fonts and registry items under `dist/nsh-foundation`.

Run `caddy run --config deploy/Caddyfile` from the repository root for clean URLs and Brotli/gzip negotiation at `http://127.0.0.1:8080`. Verify the response headers and exact bytes with `python3 scripts/ui-baseline/check_web_encoding.py http://127.0.0.1:8080`. Local full builds and `scripts/docs-web.sh --release` recompress the main Wasm file at Brotli quality 11. Use `scripts/docs-web.sh --dev` for fast local builds. CI defaults to quality 8, so use `--release` for publishing from CI. The optional `NSH_WEB_BROTLI_11=0|1` override takes precedence. Plain NSH commands and side modules keep the NSH defaults. The Caddy configuration applies only to self-hosted deployments. For ChatGPT Sites, run `scripts/docs-web.sh --release` and package `.openai/hosting.json`, `dist/client` and `dist/server` only. Run `python3 deploy/sites-build.py` to repackage an existing gallery. The Worker serves precompressed Wasm through the Sites ASSETS binding. The edge normalizes Accept-Encoding and can transcode for gzip-only browsers. Keep no-transform off these responses. Use `scripts/docs-web.sh check` to check the gallery and its TSX examples. See the [Rust routing benchmark](docs/rust-routing-benchmark.md) for measurements and browser tests.

Open `/create` to customize a shadcn preset and preview it in Native Shell.
The page reads shadcn's `preset`, `base`, `rtl`, `pointer`, and `template`
URL parameters on load.
**Get code** provides startup and apply commands, the selected preset's
shadcn registry item, and a Native Shell starter with a copyable `nsh.json` and registry preset.
The [Create comparison script](scripts/ui-baseline/create_comparison.py)
captures the desktop and touch layouts in light and dark against shadcn
Create. Its report includes paired viewport screenshots of both previews,
visible dashboard card crops, layout bounds, and frames for theme selection,
export, and the mobile picker swipe. The full-preview audit checks the card
inventory, card bounds, scroll endpoints, and the direct Preview 03 canvas
against the complete shadcn Create baseline. Use a shadcn-baselines checkout
containing the complete Create capture, starting at revision
10681ff41c79c966992ebab9d3dd68ed4ed8994c.

Run the option matrix and the export checks against a packaged Web build:

```sh
python3 scripts/ui-baseline/create_comparison.py --site dist/nsh-foundation --out target/create-comparison
python3 scripts/ui-baseline/create_full_preview.py --site dist/nsh-foundation --reference ../shadcn-baselines/create --out target/create-full-preview --require-exact
python3 scripts/ui-baseline/create_options.py --site dist/nsh-foundation --out target/create-options
python3 scripts/ui-baseline/create_reference_options.py --out target/create-reference
python3 scripts/ui-baseline/create_exports.py --site dist/nsh-foundation --out target/create-exports
python3 scripts/ui-baseline/create_menu_regression.py --site dist/nsh-foundation --out target/create-menu
python3 scripts/ui-baseline/create_preview_regression.py --site dist/nsh-foundation --out target/create-preview
```

The option matrix keeps menu screenshots, sampled interaction frames and settled
screenshots at desktop and touch widths. The export checks read the copied
preset and project commands, then request the packaged starter files.

Open `/blocks` for Relay, the responsive chat block. Create and switch conversations, add files with the native picker, and send with Enter or the Send button. Shift+Enter starts a new line. Messages and attachment metadata stay in the current demo session.

If the CLI reports a stale generated package name after a crate rename, move aside `.nsh/rust` and run the package command again. Native Shell regenerates that directory.

### App icon and desktop tray

The gallery uses [the 1024 px PNG](apps/docs/assets/favicon.png) for all
package targets. Linux and Windows also ship a [32 px tray icon](apps/docs/assets/tray.png)
taken from the Web package's `icons/32.*.png`. Refresh it when replacing the app icon.

On Windows and Linux, clicking the tray icon or launching a second instance
brings the existing window forward. The tray menu opens Components or Create
and can quit the app. Closing the last window still exits. Linux needs a
panel with StatusNotifierItem support. The gallery restores its window bounds
on launch. These settings belong to the gallery and leave library consumers
and generated starter projects unchanged.

## Git hooks

Install the repository hooks once per checkout with `git config core.hooksPath .husky`.
The pre-commit hook runs formatting, fixes, and Clippy, then stages tracked changes.
The pre-push hook runs `cargo check`. When pushing to `origin/main`, it then
syncs the exact committed tree to the Sites source repository.

Add the Sites source URL from your project's write credential response with
`git remote add sites <remote_url>`. With Work proxy authentication, Git uses
the existing session. With a token credential, supply the short-lived token in
`SITES_PUSH_TOKEN` for the push. Keep it out of tracked files and remote URLs.
Use `git push --dry-run --no-verify` for a GitHub-only dry run because Git also
invokes the pre-push hook during a dry run.

Sites source sync runs before GitHub accepts the push. It stops if Sites has
changes missing from the pushed tree. Production publication requires
publish-on-push for the Sites project or a separate Sites deployment.

## Compose a Drawer

Use `components::rsx!` with Native Shell TSX-style tags and camelCase
attributes. `<Div>` is an alias for `<View>` in RSX. Use `{expression}` to
embed Rust values.
`DrawerRoot` creates the open state by default, and `DrawerContent` builds
its children when the drawer opens. Pass `drawer={drawer}` to share explicit
open state with Rust code.

```rust
use components::rsx;
use nsh_core::prelude::IntoElement;

pub fn example() -> impl IntoElement {
    rsx! {
        <DrawerRoot>
            <DrawerTrigger>
                <Text>Open Drawer</Text>
            </DrawerTrigger>
            <DrawerContent accessibilityLabel="Move Goal">
                <Div style={{ padding: 16, gap: 8 }}>
                    <Text style={{ fontSize: 20 }}>Move Goal</Text>
                    <Text>Set your daily activity goal.</Text>
                    <DrawerClose>
                        <Text class="text-primary-foreground">Done</Text>
                    </DrawerClose>
                </Div>
            </DrawerContent>
        </DrawerRoot>
    }
}
```

Inline style objects accept numeric `padding`, `paddingHorizontal`,
`paddingVertical`, `gap`, `fontSize`, `width`, `height`, and `borderRadius` values. Use `style={body_style}` to apply a Rust
`StyleRefinement` function for other styles.

In plain Rust, use `drawer_trigger().child(text("Open Drawer"))` inside
the `DrawerRoot::new` closure. Use `drawer_content().child(|| ...)` for
the lazy body. Compose the heading with `drawer_header().child(...)` and
its `drawer_title()` and `drawer_description()` children. Group actions with
`drawer_footer().child(...)` and use `drawer_close()` to close the panel.
Set `accessibility_label`
when those contents do not name the button, such as an icon-only trigger. Use
`DrawerTrigger::render` or `DrawerClose::render` to use your own
Native Shell view as the button. `DrawerContent` creates the `DrawerPortal`
and `DrawerOverlay`, and exposes `swipe_handle` to style its interactive
`DrawerSwipeHandle`.

## Drawer examples

| Example | Behavior |
| --- | --- |
| Delivery time | Select a slot and confirm. The drawer opens on the right on desktop and from the bottom on mobile. |
| Position | Opens from any of the four edges. |
| Swipe Handle | Drag the bottom panel toward the edge to dismiss it. |
| Nested | Open four layers and return to the previous layer when one closes. |
| Non Modal | Keeps the background interactive and stays open when you click outside. |
| Snap Points | Drag or operate the handle to switch between 31 rem and full height. |
| Responsive | Edit a profile in a centered dialog from 768 px upward and a bottom drawer on narrower windows. |

Drawer state, positioning, gestures, and slots live in the component library. The gallery owns the Drawer examples and page layout. [Drawer component](crates/components/src/drawer/drawer.rs) · [Drawer previews](apps/docs/src/examples/drawer_examples/mod.rs) · [Gallery layout](apps/docs/src/docs.rs) · [Upstream references](vendors/shadcn/README.md)

```sh
cargo fmt --all --check
cargo test --workspace
```
