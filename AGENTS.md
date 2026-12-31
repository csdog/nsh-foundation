# nsh-foundation

- Read [.agents/skills/karpathy-guidelines/SKILL.md](.agents/skills/karpathy-guidelines/SKILL.md) before implementing or reviewing changes.
- Keep the application, state and handlers in Rust. Use Native Shell's Rust APIs and Web target.
- Put reusable components in `crates/components`. The library must remain independent of the documentation app.
- For new or updated components, group base styles in functions that take and return `StyleRefinement`, and apply them with Native Shell's `.style_with(...)`. Example: `div().style_with(panel_style)`.
- Define public component inputs as named Rust props structs. Use Native Shell TSX-style tags and camelCase attributes in `rsx!` examples.
- Put the Web entry point, gallery layout, preview examples, and demonstration assets in `apps/docs`. Keep shadcn sources in `vendors/shadcn/<component>` and third-party design assets under their vendor in `vendors`.
- Put tests that start the gallery in `apps/docs/tests` and standalone component tests in `crates/components/tests`.
- Use the upstream Base UI Drawer docs and pinned source listed in `vendors/shadcn/README.md` as the behavior baseline.
- From the workspace root, verify changes with `cargo fmt --all --check`, `cargo test --workspace`, and `scripts/docs-web.sh`. For interaction changes, exercise applicable examples in a browser at desktop and mobile widths.
- Keep downloaded upstream checkouts and generated builds out of Git.

## Color selection

Apply this order to components, docs, Blocks, charts and authored examples.

1. Use the semantic role from the active theme, such as `theme().background`,
   `foreground`, `card`, `muted_foreground`, `border`, `ring` or the paired
   `primary` and `primary_foreground`. Respect scoped preview overrides in
   components via `crate::theme::theme`. In TSX use semantic classes such as
   `bg-card text-card-foreground`.
2. For a specific hue without a semantic role, use `nsh_core::element::palette`,
   e.g. `palette::NEUTRAL.shade(100)` or `palette::BLUE.shade(500)`. Use
   `AdaptiveColor::new(light, dark)` when the two appearances differ.
   Use the matching Tailwind shade in TSX.
3. For absolute black, white and transparency use `palette::BLACK`,
   `palette::WHITE` and `AdaptiveColor::TRANSPARENT` or `transparent_black()`.
   Express opacity explicitly, e.g. `palette::BLACK.opacity(0.10)` for
   `bg-black/10`. Black and white have no numbered shades.

Avoid inline hex, RGB, HSL and arbitrary hex classes. Keep exact brand colors,
reference-specific surfaces, theme definitions, imported syntax colors and
test markers at their source, with a name or comment explaining the constraint.
Preserve runtime color computations and user input. Change generators at their
source and leave vendor snapshots intact. Check both appearances and scoped
previews. Preserve existing overlay opacity and baseline thresholds during
refactors.

## Documentation source layout

- Group examples under `apps/docs/src/examples/<component>_examples/`. Put an
  authored variant's Rust, RSX, and TSX files together as
  `<variant>_rust.rs`, `<variant>_rsx.rs`, and `<variant>.tsx`. Keep shared
  renderers and module declarations with their component. Generated TSX and
  RSX wrappers use the gallery registration tables.
- Group page implementations under `apps/docs/src/docs/<page>/`, with Blocks
  examples under `apps/docs/src/blocks/gallery/`. Preserve shadcn registry
  paths inside `vendors/shadcn/blocks/<block>/` so the Blocks code viewer can
  present the upstream file tree.

## Drawer examples

Use these three forms when documenting Drawer. The trigger and close button
get their visible text from child elements. Set an accessible label on the
panel and on any control whose children do not provide an accessible name.

### Rust builders

Create the shared state with `Drawer::new(signal(false))` and pass it to
`DrawerRoot::new`. Pass a closure to `drawer_content().child(...)` so the body
builds when the drawer opens. Set the panel name with `accessibility_label`.

```rust
use components::{
    div,
    drawer::{
        Drawer, DrawerRoot, drawer_close, drawer_content, drawer_description,
        drawer_footer, drawer_header, drawer_title, drawer_trigger,
    },
};
use nsh_core::{element::StyleRefinement, prelude::*};

fn body_style(style: StyleRefinement) -> StyleRefinement {
    style.flex_1().gap_2()
}

fn example() -> impl IntoElement {
    let drawer = Drawer::new(signal(false));
    DrawerRoot::new(drawer, move || {
        div()
            .child(drawer_trigger().child(text("Open Drawer")))
            .child(
                drawer_content()
                    .accessibility_label("Move Goal")
                    .child(|| {
                        div().style_with(body_style)
                            .child(drawer_header()
                                .child(drawer_title().child(text("Move Goal")))
                                .child(drawer_description().child(text("Set your daily activity goal."))))
                            .child(drawer_footer()
                                .child(drawer_close().child(text("Done"))))
                    }),
            )
    })
}
```

### Rust RSX

Import `components::rsx` and use Native Shell TSX-style tags and camelCase
attributes. Use `<Div>` for layout containers. It is an alias for `<View>`.
Braced expressions contain Rust. `<DrawerRoot>` creates its open state by
default. Pass `drawer={drawer}` to share an existing Rust state.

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

### Native Shell TSX

Use `Text` and `View` from `nsh`, and use the Drawer parts from
`nsh-foundation/native` in the TSX example.

```tsx
import { Text, View } from "nsh";
import {
  DrawerClose,
  DrawerContent,
  DrawerRoot,
  DrawerTrigger,
} from "nsh-foundation/native";

export function DrawerExample() {
  return (
    <DrawerRoot>
      <DrawerTrigger>
        <Text>Open Drawer</Text>
      </DrawerTrigger>
      <DrawerContent accessibilityLabel="Move Goal">
        <View style={{ padding: 16, gap: 8 }}>
          <Text style={{ fontSize: 20 }}>Move Goal</Text>
          <Text>Set your daily activity goal.</Text>
          <DrawerClose>
            <Text class="text-primary-foreground">Done</Text>
          </DrawerClose>
        </View>
      </DrawerContent>
    </DrawerRoot>
  );
}
```

Keep the guide in sync with the [Rust snippet](apps/docs/src/examples/drawer_examples/demo_rust.rs),
[RSX example](apps/docs/src/examples/drawer_examples/demo_rsx.rs), and
[Native Shell TSX example](apps/docs/src/examples/drawer_examples/demo.tsx).

## Component documentation

Use a zero-argument builder when visible content belongs in children, as in
`button().child(text("Save"))` and `badge().child(text("In progress"))`.
Use `accessibility_label` for a name that the visible children cannot supply.
Preserve typed slots for compound components such as Card and Carousel.

Keep the Rust builder example and its RSX counterpart focused on the
component API. Use component tags when they exist and embed the actual Rust
builders when a component requires Rust state or typed parts. Copied RSX
examples must compile with the component library and Native Shell, without
importing the documentation app.

Put standalone Rust and RSX examples in a source file with a public
`example()` entry point. Declare it with
`documented_example!(name, "path.rs")` from the gallery macro module so
the compiler and code tab read the same file. Use the generated `CODE`
in the tab and use its **Run example** control to verify the copied code.
For shared gallery files, register the renderer and file in the gallery table.
The docs build extracts the selected function and its helper dependencies.
Keep unrelated variants and gallery-only wrappers out of copied code.
Register dedicated RSX compositions with `rsx "examples/.../name_rsx.rs"`.
Check every copied Rust and RSX example in isolation with
`cargo check --locked -p docs --test snippets --features check-snippets`.
After packaging, exercise both code tabs and their **Run example** controls
with `python scripts/ui-baseline/rust_examples.py` and repeat at
`--width 390`. Use `--only item` for the Item icon and size checks.

Declare standalone TSX examples in
[`tsx_examples.in`](apps/docs/src/tsx_examples.in) and use the generated
`EXAMPLE` descriptor in the card. It supplies the source shown and copied
by the tab. `scripts/docs-web.sh` generates the Native Shell imports for
**Run example** from the same table. For a gallery demo or variant, match
its existing identifier from `gallery_examples.in` or `gallery_variants.in`.
Show the actual component composition, including props, state and callbacks.
Keep reusable Rust bindings in the library. Do not import a Rust demo or
`GalleryVariant` as a substitute for the TSX source. After packaging, run
`python scripts/ui-baseline/tsx_examples.py` to mount every TSX entry.
Repeat with `--width 390`. Registry aliases for the same file and export
share one card. Scope assertions to the active `tsx-example-<id>` slot
and use the page for portaled content. Run `python scripts/ui-baseline/web_chunks.py
--site dist/nsh-foundation --encoding br --all-articles` to verify the single main Wasm and Rust route loading.

The first demo on every component page must offer Preview, Rust, RSX,
and Native Shell TSX. Link to upstream React examples through Base UI
reference. Label TSX demo exports as such when the native module exposes
the Rust demo as a whole.

## Acceptance SOP

### 1. Define observable outcomes

- List the affected component routes, states, input methods, and breakpoints.
  Record the expected result for each case from the requested behavior and
  the repository's baseline. [Pinned references](vendors/shadcn/README.md)
- Verify at a desktop width and a mobile width. Use 1280 × 900 and 390 × 844
  as starting points. For responsive changes, also check both sides of the
  actual breakpoint. For a regression, reproduce the original interaction
  in the affected example before checking the fix.

### 2. Write and verify the docs

- Put the primary interactive demo directly below the introduction. Its tabs
  are **Preview**, **Rust**, **RSX**, and **TSX**, in that order. Link to
  upstream material through **Base UI reference**.
- Start with a minimal runnable example, then show the variations that change
  usage or behavior. Include the required imports and registration, where
  needed. Explain state ownership, defaults, event payloads, and accessibility
  names where they matter. Keep the API reference tied to shipped names.
- Show the public Rust builders and real RSX component tags. Use Rust
  interpolations for typed parts or state when needed. In TSX, show the
  Native Shell API and identify any exported Rust demo by name so readers
  know what it renders.
- Open the first card and copy each source tab. Compare the clipboard with
  the intended source, compile the Rust and RSX samples, and type-check the
  TSX with `scripts/docs-web.sh check`. Run the TSX from its own tab and
  exercise its behavior. Check that hiding it and switching between demos
  place the right example in the right card. Make sure the initial preview
  illustrates the documented behavior.

### 3. Verify UI and animation frame by frame

- Observe the initial frame, the frame immediately after input, the active
  transition, the settling frame, and the final state. For a gesture, include
  finger down, movement before and after activation, release or cancel, and
  any snap or rebound. Record frames around a jump, flicker, or clipping issue
  as well as the endpoints.
- Use a browser recording or frame captures to inspect movement. For
  repeatable assertions, use `Clock::manual` with the headless harness,
  advance in small steps with `run_for` such as 16 ms samples around the
  transition, and inspect `screen().layout_nodes()`, scroll offsets, or
  accessibility state at each checkpoint. Keep motion
  enabled for the normal animation run. A screenshot or state assertion
  after settling covers the endpoint only.
- Verify direction, timing, easing or spring behavior, and final placement
  against the component's intended behavior. Check for one-frame flashes,
  layout shifts, clipping, or a stuck overlay. Exercise an interruption
  such as reopening during close or reversing a drag. Verify that focus,
  hit targets, and accessibility state are correct once the interaction
  settles. Repeat with reduced motion enabled.

### 4. Verify mobile gestures and input conflicts

- Test with touch input and report the device, emulator, or browser touch
  emulation. Verify OS-level gestures on the relevant platform. Cover the gestures
  the component supports, including edge swipes, drag handles, long press,
  and system back where applicable. Exercise slow drags, quick flicks,
  short moves below the threshold, reversals, and cancellation. Confirm
  that taps still work and the intended snap, dismiss, or rebound happens.
- Check nested scrolling in and across the gesture axis, including at both
  ends of the inner scroll range. Verify which surface consumes the input,
  when scrolling hands off, and whether the page moves or activates a
  control unexpectedly. Test desktop mouse drag, wheel or trackpad input,
  and keyboard behavior independently where supported.
- Where the component opens a mobile overlay, check safe areas, the on-screen
  keyboard, scroll locking, and access to close or confirm controls. Repeat
  with the relevant screen sizes and orientations if they change the layout.

### 5. Record the result

- Follow the baseline review and reporting process below for visual changes.
- Run the workspace checks listed above for code changes. Use the Web build
  under review for browser acceptance. Reuse the repository's regression
  patterns. [Drawer](apps/docs/tests/drawer.rs) ·
  [Carousel](apps/docs/tests/carousel.rs) · [Mobile edge swipes](apps/docs/tests/blocks.rs)
- For each affected route, record the build or commit, viewport, input method,
  test outcome, and any frame evidence relevant to the change. Mark each case
  as passed, failed, or unverified. List an unavailable browser or device
  separately from completed headless checks.

## UI baselines and reports

### Component screenshot acceptance

- On Web, Android, iOS, Linux and Windows, every component baseline
  (including the default example, variants, interaction states and animation
  frames) must come from a standalone fixture. This applies to NSH regression
  checks and shadcn comparisons, including replacements for old baselines.
- Mount only the real example for the requested state. Capture the component
  directly with the minimum stable padding needed for shadows, focus rings
  and complete overlays. Size the fixture before rendering. On phones the
  raw app window may contain only that fixture and its neutral background.
  Never crop, mask or resize a docs screenshot to create a component baseline.
- Before capture, assert the fixture root, expected controls, state and visible
  bounds. Reject any image containing unrelated UI such as docs navigation,
  article titles or descriptions, Preview/Rust/RSX/TSX tabs, code, installation
  instructions or adjacent examples. Inspect both themes before publication.
  Two identical captures prove repeatability only. They cannot validate scope.
- If a fixture is missing, report the case as blocked and add the fixture
  before recording. Never fall back to the docs route. Re-capture legacy
  whole-page images in isolation and review them before replacing the baseline.
  Keep the existing thresholds. For example, `accordion-phone-dark.png` must
  show only the default Accordion with its first panel expanded.
- Reserve full-page captures for explicit page, routing or viewport tests.
  Give them separate case IDs, reports and storage. They do not count toward
  component coverage or qualify for component publication.

### Verification and publication

- Track cross-platform coverage, upcoming cases, and verification status in the
  [UI and animation baseline plan](docs/ui-animation-baseline-plan.md).
- Use `scripts/ui-baseline/plan.json` and `run.py list --platform <platform>`
  to identify coverage. Target changes with `--case`. Review planned Web
  cases before marking them required in the plan. A missing approved image
  fails a required case and leaves a planned case pending.
- Run `scripts/ui-baseline/motion.py` for Web Drawer, Switch, or Carousel
  changes. Read the sampled positions and colors in `result.json` alongside
  the frame images. For desktop changes to those components, run Linux and
  Windows animation capture and review intermediate pixels alongside the
  sampled GIFs. For mobile Drawer or Carousel changes, run the Android and
  iOS motion workflows. Review the video and presentation timestamps
  around the input checkpoints, including the held frame on iOS.
- Follow Compose Foundation's component parity process. Identify component,
  variant, state, theme, viewport, and platform before capture. Record the
  source commit, rendered build, OS or browser, device, scale, locale, and
  motion settings. Compare the same state under matching conditions. Keep
  interaction, accessibility, and animation evidence with the acceptance
  record. Use standalone fixtures on all five platforms for shadcn visual
  review. On Linux and Windows, size the test window before capture and
  capture its client area with the fixture, its padding, and any open overlay.
  Run viewport behavior on the real page.
  [Component fixture capture SOP](apps/docs/tests/baselines/README.md#component-fixture-capture-sop) ·
  [Compose Foundation SOP](https://github.com/csdog/compose-foundation/blob/main/docs/shadcn-component-sop.md#L27-L74)
- Use the same approved NSH baseline commit SHA for every platform in a
  cross-platform run. Published NSH references belong in
  `csdog/nsh-foundation-baselines`. Store static captures in
  `<platform>/<component>/` with their component index. Use its
  pinned `shadcn-baselines` submodule for upstream visual review. Run local
  verification against that checkout and the SHA resolved by the source repository workflow.
- Run `scripts/ui-baseline/run.py verify` for comparison. Examine `report.md`,
  `failures.md`, and `overview.png`. Preserve the full report bundle so the
  links to original captures, expected images, differences, and upstream
  provenance still resolve. Mark missing or unavailable platform coverage
  explicitly. Component PRs verify affected fixtures and page captures separately on all
  covered platforms. Shared layout, fonts, themes, NSH and tooling changes
  trigger the full five-platform static suite. Run the same suite daily.
  Treat any failed capture or missing interaction receipt as unresolved.
  Never promote a failed verification. Use publish labels only after review. Native evidence
  comes from the corresponding host or simulator. [Compose Foundation report](https://github.com/csdog/compose-foundation/blob/main/shadcn/validation/report.py)
- Use `review` to capture twice in the fixed environment. It produces a
  candidate when both images are pixel-identical. If capture order affects
  rendering, repeat the same capture phase in two independent jobs and
  retain both reports. Require pixel-identical images from those jobs and
  document the capture-order difference. Review the selected capture against
  the saved baseline and matching shadcn example. Publish approved images in
  a separate baseline commit with source SHA, environment, and review
  evidence. Verify a fresh capture against that exact commit after
  publication. [Commands and artifacts](apps/docs/tests/baselines/README.md)
- Run component publication in review mode first. Once all target platform
  candidates have been approved, use `publish:<component>` or
  `publish:<platform>:<component>` on the source PR. Review the publication
  result and published SHA in the source workflow summary.

- Follow the [animation baseline SOP](docs/animation-baseline-sop.md) for
  frame review, two independent captures, and animation publication. Read
  visual references through the baseline repository's root, platform, and
  component indexes.
