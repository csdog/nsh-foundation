# UI baselines

The baselines use the same gallery and interaction paths as the docs app.
Like Compose Foundation's Roborazzi tests, recording is an explicit step.
Verification compares a fresh capture against the saved PNGs.

The Web matrix loads an isolated preview from each component route. For
example, `/docs/components/accordion?fixture=first&theme=light` mounts the
first example without the docs layout. A named fixture uses the preview
label in lowercase with only ASCII letters and digits, e.g.
`/docs/components/bubble?fixture=showmorecollapsible&theme=dark`.
Only Blocks, Installation and Create capture the gallery page.

Desktop component captures start at 720 × 520 to match the hosted examples
in the pinned shadcn coverage metadata. Drawer uses 800 × 680 to show every delivery option. Sidebar uses 800 × 560
on desktop. Both stay above their 768px mobile breakpoint. Phone
captures start at 390 × 844.
Each example has 24px of padding. Grow the viewport before capturing a
taller example. Keep portaled content and shadows in the viewport. Do not
crop a docs card, include the code tabs, or rescale the result to match an
older baseline. Review old card baselines before publishing replacements.

Static diff PNGs show the baseline (or repeat), actual and highlighted diff
at original scale, aligned at the top left. Orange marks missing area,
green marks added area, and magenta marks changed pixels in the overlap.
Gray padding belongs to neither image. Any size mismatch fails. For equal
sizes verification allows up to 1% of pixels with an RGB channel delta
greater than 8. Repeat checks require exact pixels.

The native default matrix covers Accordion, Textarea, Drawer open, Switch on,
Carousel advanced, Blocks, Installation and Create. Every case
runs in light and dark mode. The screenshots capture settled states. The
existing gesture and animation tests cover transitions and input behavior.

## Select screenshot cases

`scripts/ui-baseline/plan.json` lists the native defaults and extra Web
cases for nested Drawer, Carousel boundaries and RTL, focused and disabled
Switch, and open Popover. Print the selected component, variant, state,
platform, viewport and theme with `python scripts/ui-baseline/run.py list`.
Use `review --case <name>` to generate an extra case's first candidate.
Repeat `--case` to review related states in the same capture. In Actions
set `mode=review` and pass comma-separated case names or globs in `case`.
Use `platform=all` for a batch applicable to all five platforms.
Pinned Web screenshots are picked up by routine verification. Set `required`
to `true` once every viewport and theme for a case is approved. A missing
required baseline fails verification. An explicitly selected planned case
without a baseline is reported as pending.

## Web motion

Run `python scripts/ui-baseline/motion.py` after building the Web gallery.
Repeat `--case drawer`, `--case switch`, or `--case carousel` to target the
motion check. Drawer uses the Playwright clock to capture entry and reversal
frames. Switch freezes the browser transition timeline and samples its
track and thumb. Both run with normal and reduced motion. Carousel uses
a touch input sequence and captures held and settled frames. Cases with a
pending held gesture still assert that releasing settles at the next slide.
Inspect the frame PNGs, `report.md` and measurements in `result.json` under
`target/ui-motion/web/`. Run the source repository workflow with Web and `mode=motion`
to retain the same evidence in CI.

See the [animation baseline SOP](../../../../docs/animation-baseline-sop.md)
for CI verification, candidate review, and publishing.

## Desktop motion

Run [Animation baselines](../../../../.github/workflows/animation-baselines.yml)
with `mode=review` and `platform=linux` or `platform=windows`.
Each run captures Drawer opening and closing, Switch toggling both ways,
and Carousel dragging with a mouse and snapping to the next slide.
Inspect `report.md`, the checkpoint PNGs, and the sampled GIFs.

On Windows, run from Git Bash and set `NSH_BASELINE_BASH` to its Windows path.
For a local Linux capture with GTK, Xvfb, and xwininfo installed:

```sh
GDK_BACKEND=x11 GTK_A11Y=none GSETTINGS_BACKEND=memory LC_ALL=C.UTF-8 TZ=UTC \
  xvfb-run -a -s '-noreset -screen 0 1440x1000x24 -dpi 96' \
  python scripts/ui-baseline/desktop_motion.py --platform linux
```

On either platform, `--case drawer`, `--case switch`, or `--case carousel`
captures one component.

## Mobile motion

Run the source repository workflow with Android or iOS and `mode=motion` to record
Drawer dismissal and Carousel swipe on the actual host. Use `case=drawer`
or `case=carousel` to target one gesture. Each recording includes video,
PNG frames, video presentation timestamps, and host timestamps for the
input checkpoints. The iOS test also captures a held screenshot before
releasing the finger. Android records the continuous swipe in the video.
Review movement across the input interval and the final state separately.

To run this locally with FFmpeg and a supported simulator or emulator:

```sh
python scripts/ui-baseline/native_motion.py --platform android --device emulator-5554
python scripts/ui-baseline/native_motion.py --platform ios --device 'iPhone 16 Pro Max'
```

## Web

Use Python 3.11 or newer, the Native Shell prerequisites from the project
README, and the Linux DejaVu core and extra font packages. The runner uses
Playwright's pinned Chromium, the DejaVu font configuration, UTC, an
English locale, and fixed calendar time. Desktop uses 1280 × 900 and
phone uses 390 × 844 with touch enabled. Component captures crop to the
main preview card, or its visible top when it is taller than the viewport.
Drawer's open state and the standalone screens keep the entire viewport.

```sh
python -m pip install -r scripts/ui-baseline/requirements.txt
python -m playwright install --only-shell chromium
git clone --recurse-submodules https://github.com/csdog/nsh-foundation-baselines.git ../nsh-foundation-baselines
baseline_sha=$(git -C ../nsh-foundation-baselines rev-parse origin/main)
baseline_args=(--baselines ../nsh-foundation-baselines --baseline-revision "$baseline_sha")
scripts/docs-web.sh
python scripts/ui-baseline/run.py verify --platform web "${baseline_args[@]}"
```

### Create canvases and cards

Use the `create` directory from the shadcn-baselines revision `e3d5f9c`
or a descendant that includes its `coverage.json` and full canvas PNGs.

```sh
python scripts/ui-baseline/create_full_preview.py --site dist/nsh-foundation \
  --reference /path/to/shadcn-baselines/create \
  --out /tmp/nsh-create-fixtures
```

The report records position and size differences in `delta`, and differences
at the four crop edges in `edgeDelta`. A geometry mismatch requires an edge
to be off by more than one pixel, accounting for fractional reference crops.
The pixel comparisons still use the original PNG boundaries.

### Create scrollbar viewports

The normal Create designer has separate scroll surfaces for the preview and
customizer. Keep the full browser viewport, including the preview frame,
for scrollbar captures. Playwright's default launch hides Chromium's native
scrollbars. The scrollbar runner removes that flag for both sites.

```sh
python scripts/ui-baseline/create_scrollbars.py --source nsh --verify \
  --site dist/nsh-foundation --reference /path/to/shadcn-baselines/create/scrollbars \
  --output /tmp/nsh-create-scrollbars
```

The 48 screenshots cover six positions in each of the first two previews
at desktop and phone widths in both color schemes. The report records scroll
offsets, available travel, scrollbar settings and viewport pixel differences.
Verification checks desktop thumb dragging and phone swipes. With `--reference`,
the page summary compares the range and offset for all three scroll surfaces
in every viewport. Open the desktop Menu or the final Base control on mobile
to verify component library, direction, cursor, preview, appearance and zoom.
These options should not extend the design rail. The isolated
canvas remains available for card comparisons. Use `--source shadcn` to
recapture reference viewports and record the Chromium version in the report.

### Complete Web page review in Actions

Dispatch **NSH UI baseline** with platform `web`, mode `page-review`, and
the full `page_reference_revision` from `csdog/shadcn-baselines`. The job
builds the site once and uses Chrome for Testing 156 to match the Chromium
release series used to capture the page references. It archives the browser
version and the Create, Blocks, Charts and Typeset whole-page and standalone
reports. Review viewport geometry, missing reference
assets and pixel differences before publishing updated NSH baseline images.
Publish these reports and captures under `web/page-review/` in the baseline
repository. Regular Web verification checks the component baseline inventory
and leaves the page-review captures to the dedicated workflow.

The job also writes `page-summary.md` alongside the suite directories. Run
`python scripts/ui-baseline/page_summary.py target/ui-baseline/web --require-exact`
to require exact matches across all suites. A successful capture alone only
confirms the run finished. Exact matches require identical dimensions and RGB
pixels across the full image. Masked regions, crop offsets and rounded overlap
scores cannot establish exact parity. Review missing upstream images separately.

Add `--reference /path/to/shadcn-baselines` to the summary command to
report the NSH navigation and page body separately. The header covers the
first 64 rows at 1440 px and 58 rows at 390 px, including both sites’ bars.
The body starts immediately below that boundary. Both regions use the
original page coordinates. When dimensions differ, RGB errors cover only the
overlap and the affected region cannot match exactly. A missing region
produces `N/A` for its group’s mean. Create uses the 48 scrollbar viewports because
the full canvases have no site navigation. The whole-page check stays strict.

### Standalone Charts examples

Capture individual Charts previews using the iframe widths in the shadcn
Charts manifest. Use the normal category routes for whole-page comparisons.
For example, `/charts/tooltip?preview=5&width=419&theme=dark` opens the fifth
Tooltip example in a 419 px frame on a sufficiently wide viewport. Preview
numbers are one-based and follow the gallery order.

For references cropped from a shadcn category page, the comparison aligns
the standalone capture with the rendered iframe origin in the manifest.
The report includes the pixel offset within the reference crop. Compare the
measured fixture width and height to the manifest's `cardFrameBounds` rounded
to the nearest device pixel at 1×. This `cardLayout` diagnostic distinguishes
a layout change from a larger clip around a fractional iframe edge. The
strict result still checks the entire unmodified screenshot against the PNG.

```sh
python scripts/ui-baseline/chart_fixtures.py --site dist/nsh-foundation \
  --reference ../nsh-foundation-baselines/shadcn-baselines/charts \
  --output /tmp/nsh-chart-fixtures
```

Run the same command with `--pages-only` and a separate `--output` to
capture all seven category pages in light and dark at both viewport sizes.
The page capture keeps the fixed header once and records the full
scrollable gallery. The report includes both image sizes and the compared
pixel area. Each page also reports its cards at the reference page coordinates
under `cards`. This reveals layout shifts that the standalone route cannot
reproduce. These diagnostics do not replace the independent captures.

### Typeset previews and blocks

Capture each Typeset scene through its standalone preview route. The
runner saves the full preview and each rendered block at its own bounds.
Each block reports a comparison at its own crop origin and at the
reference location within the preview. The second score includes layout
changes from preceding blocks. The summary reports exact matches at the
reference location separately to identify crop rounding differences.
Only the independently measured block counts toward the strict result.

```sh
python scripts/ui-baseline/typeset_fixtures.py --site dist/nsh-foundation \
  --reference ../nsh-foundation-baselines/shadcn-baselines/typeset \
  --output /tmp/nsh-typeset-fixtures
```

Use `--pages-only` with a separate output directory to capture the complete
Typeset designer for each scene. This uses the reference desktop and phone
viewports and includes the controls, header, and visible part of the preview.

## Linux, Windows, Android, and iOS

Use the pinned Native Shell CLI and the actual host listed below. For
native screenshots the runner drives the gallery using `nsh test --target`
and captures the native window. Keep the device, OS image, font scale,
display scale, and system settings consistent between record and verify.

| Target | Capture host |
| --- | --- |
| Linux | Linux with GTK 4.14+ and GStreamer development packages, a 1× display, and a 1280 × 900 app window |
| Windows | Windows desktop session with the Native Shell Windows host and Git Bash at 100% scaling. Static page tests request a 1022 × 688 client, which fits the hosted 1024 × 720 work area. Legacy 1028 × 749 references require separate review. Motion captures keep their existing viewport. |
| Android | Native Shell Android toolchain and a booted emulator selected by ADB serial |
| iOS | macOS with Xcode and a booted iPhone simulator selected by name or UDID |

Use the command for your host with the `baseline_args` from the Web setup.

```sh
python scripts/ui-baseline/run.py verify --platform linux "${baseline_args[@]}"
python scripts/ui-baseline/run.py review --platform windows --case accordion "${baseline_args[@]}"
python scripts/ui-baseline/run.py review --platform android --device emulator-5554 --case '*swipe*' "${baseline_args[@]}"
python scripts/ui-baseline/run.py review --platform ios --device 'iPhone 16 Pro Max' --case '*swipe*' "${baseline_args[@]}"
```

Use `review` on the relevant host for first-time or intentional baseline
updates. Dispatch the private UI baseline workflow to capture, review, or
verify a native platform. GitHub-hosted jobs use Debian 13 with Xvfb, the
Windows desktop host, an Android API 35 emulator, or the Xcode simulator.
Start Windows with `--case accordion`. Start Android and iOS with
`--case '*swipe*'` to check Drawer dismissal and Carousel advancement through
the platform's native drag input.
Use `--case '*'` to capture every gallery route on a native host.

The Linux reference environment uses Debian 13, GTK 4.18.6, GStreamer
1.26.2, the DejaVu core and extra font packages, and a 96 DPI Xvfb display.
The runner fixes GTK to Cairo and 1× scaling, isolates the Fontconfig setup,
and selects DejaVu Sans as GTK's default. GTK caret blinking is disabled for
captures, and native capture waits for scroll indicators to finish fading.
A longer settling interval on Android accommodates delayed emulator frames.
A matching headless Linux command is
`xvfb-run -a -s '-noreset -screen 0 1440x1000x24 -dpi 96' python scripts/ui-baseline/run.py verify --platform linux "${baseline_args[@]}"`.

The Windows default Dropdown Menu runs in the 384 × 480 standalone
fixture. Its popup and first and last menu items must fit the client.
The API item must stay disabled and choosing Invite users → Email after
capture must update the example. A clipped diagnostic frame is ineligible
for approval. For the standalone Dialog keyboard case, use Tab and Enter to
open, Escape to close, and Enter again after capture to verify focus
restoration without pointer hover.

For Windows Popover open screenshots, the runner moves keyboard focus from the
first editing field to the trigger while the form stays open. After the capture,
Enter must close the form to verify the trigger's focus.

Use `input-focused` to review Basic Input keyboard focus. Linux captures
the visible insertion caret inside the empty field. Windows saves the
original Tab frame, which may show a selection or just the insertion caret.
After Home, it captures five original frames and repeats after a 1.2 second
hold. Each burst must include a frame with the focus outline and no caret.
Only a blinking one-pixel insertion line may differ within a burst. Its position,
height and color must stay fixed across both bursts. The focus host writes a
separate JUnit receipt even when another case in the batch fails. The first
caret-off original from each burst must match pixel for pixel. The runner
keeps all originals and records the selected filenames in `focus_evidence`.
A separate native digit entry verifies the painted insertion caret in the
populated state. Review still compares independent captures on both platforms.

For Android `combobox-filtered`, keep five full emulator PNGs after filtering
to Nuxt.js. Each sample must match the digest recorded between the measured
mount and the tap. Retain the earliest original with the insertion caret
off. Any change outside the solid 5 × 43 px Android caret, or any movement
of the caret itself, fails the burst. Compare the two selected originals
pixel for pixel in review. The baseline never participates in frame selection.

In static iOS captures, finish both Search and Combobox passes before synthetic hardware
key events. OTP Backspace can suppress the software keyboard in the same
simulator session. Keep the OTP edit and require a positive UIKit keyboard
height and at least 8 pt below the filtered list. Verify this ordering with
`--case input-group-search-submitted --case input-otp-controlled-edited --case combobox-filtered`.

## Review and update

Use `--case` more than once to target a subset, or use a glob such as
`--case 'drawer*'`. Verification fails on a missing reference, an image
size mismatch, or more than 1% of pixels differing by more than eight
levels in any RGB channel. The diff shows the expected image, actual
image, and changes highlighted in magenta. Size mismatches show the
expected and actual images side by side.

```sh
python scripts/ui-baseline/run.py review --platform web --case 'drawer*' "${baseline_args[@]}"
python scripts/ui-baseline/run.py verify --platform web --case 'drawer*' "${baseline_args[@]}"
```

`capture` renders once for inspection. `review` renders twice in independent
sessions and saves identical pairs to `candidate/`. `record` uses the same
repeatability check and saves the result to this repository's local baseline
only after every selected case passes. Use it after reviewing an intentional
change. If capture order affects rendering, compare the same capture phase
from two independent jobs pixel-for-pixel and keep both reports with the
approval. GitHub Actions offers capture, review, verify, and Web motion. It
adds counts and provenance to the run summary and retains report bundles
for failures, captures, candidate reviews, and motion checks.

## Component fixture capture SOP

Use a standalone component fixture on Web, Linux, Windows, Android, and iOS
for shadcn visual review. Mount the existing component example with only
the content needed for that case. Reuse the fixture definition across
platforms where possible. Pin the shadcn source and match the variant,
theme, interaction state, logical canvas size, and relevant content.
Record the platform, renderer or device, and scale with the capture.

| Platform | Comparison capture |
| --- | --- |
| Web | Size the browser viewport to the fixture canvas. Capture that viewport with the complete overlay. |
| Linux and Windows | Launch a window that mounts only the fixture. Set the client area to the fixture canvas size before rendering, then capture the client area directly. The image contains the component, its padding, and any open overlay. |
| Android and iOS | Mount only the fixture and keep the raw app-window screenshot. Record whether the menu opens as a touch sheet or an anchored popup. A touch sheet needs a touch-sheet reference for comparison. |

For the desktop Dropdown Menu fixture, the client area is 384 × 480 at
100% scale. The image excludes the docs header, sidebar, native title
bar, and desktop. For another case, use its declared size and allow
enough space for the entire state before capture.

Give anchored overlays enough room to open in the same direction and
alignment as the reference. For a Dropdown Menu that opens below its
trigger, capture the trigger and the complete open menu on both sides.
Check that required controls and labels are visible before accepting the
image. Mark the comparison unavailable if a same-state reference is
missing or the fixture or overlay is cut off.

Use the real page for viewport behavior, including edge flipping, nested
scrolling, focus recovery, and touch gestures. Preserve full-window
screenshots and recordings for those assertions. For example, exercise a
Dropdown Menu near the bottom of the real viewport to verify that it
flips upward. The component fixture covers the below-trigger appearance.

The Dropdown Menu pilot uses the canvas and pinned upstream example in
[`visual-fixtures.json`](../../../../scripts/ui-baseline/visual-fixtures.json).
To package it locally, use a checkout whose `nsh.json` declares
`apps/docs/tests/ui-visual-dropdown-menu.tsx` as its `entry`, then run
`scripts/docs-web.sh package --target web --out target/ui-fixture-package`.
Pass the resulting `target/ui-fixture-package/nsh-foundation` directory
to the capture command.

```sh
python scripts/ui-baseline/visual_fixture_web.py --site "$fixture_site" --output "$audit_output"
```

Capture the pinned shadcn Base Nova example with the same viewport, inset,
and browser. The standalone runner saves both themes, layout measurements,
and a provenance report with the source, dependency lockfile, and image
checksums. It uses the Chromium installation from the Web baseline setup.

```sh
node scripts/ui-baseline/capture_shadcn_dropdown_menu.mjs "$audit_output"
```

Run **NSH UI baseline** with `mode=visual-fixture` and
`case=dropdown-menu-default-open` to collect a fixture report on a selected
platform. Specify only the platforms needed for the current review. This
mode uploads capture evidence for review. Existing baseline publication
continues through its own approved workflow.

## Published baselines and shadcn references

Check out `csdog/nsh-foundation-baselines` with its `shadcn-baselines`
submodule initialized. Store approved NSH static PNGs in
`<platform>/<component>/`, alongside the component index. Use the original
filenames from `candidate/`. The platforms are Web, Linux, Windows,
Android, and iOS.
Record the source commit, device or renderer, and review evidence in the
baseline commit. Use the same full commit SHA for every platform when
verifying that set.

```sh
python scripts/ui-baseline/run.py verify --platform web \
  --baselines ../nsh-foundation-baselines --baseline-revision "$baseline_sha"
```

Set `baseline_sha` to the full approved commit from the baseline repository.
The runner reads the approved PNGs and upstream submodule pointer directly
from that commit. It can also replay older revisions with static PNGs
at the platform root. Move flat PNGs in a baseline repository PR before
republishing those cases. Automated publication writes to component
directories.
Use `--shadcn-references ../nsh-foundation-baselines/shadcn-baselines` to add
upstream screenshots to a local run. The report links the upstream sample
and its coverage metadata. Upstream screenshots support visual review.
The regression check compares the same NSH case and platform.

### Blocks comparison on Web

Package the docs once and capture the complete gallery pages and standalone
Blocks from the same build.

```sh
scripts/docs-web.sh
python scripts/ui-baseline/blocks_fixtures.py --site dist/nsh-foundation \
  --reference ../nsh-foundation-baselines/shadcn-baselines/blocks \
  --output /tmp/nsh-blocks-comparison
```

Record the Chromium version and flags, site entry and reference manifest
hashes, capture dimensions, compared pixels and reference coverage. Run twice
in independent browser launches before accepting any candidate. A dimension
mismatch always fails exact comparison regardless of overlap error.

Keep the original viewport for each standalone example. For long content,
scroll the main pane and wait for the transient scrollbar to fade between
strips. Keep the fixed rails once. A temporary full-page screenshot extends
the fixture background below the rails without resizing the NSH viewport.
Verify both rails and the restored viewport pixel for pixel. Reject any
transparent capture. Gallery pages keep the header once and capture below
the fold. Upstream image failures such as unavailable mobile Signup
thumbnails remain in the comparison score.

When the manifest records all five Signup thumbnail 404s, the Blocks runner
also writes `supplemental/signup/phone-{light,dark}.png` and a separate
`supplemental/signup/report.json` in its output directory. Each page starts
from the unmodified shadcn listing. The five hash-checked desktop examples
from the same upstream theme are center-fitted to 1440×900 and scaled to
the original rounded frame interiors. The report records the inputs, hashes
and pixel rectangles. NSH captures are used only for comparison. The page
summary lists both errors and uses the original for strict acceptance.

### Relay new chat on Web

Freeze the signed-out English ChatGPT home before editing Relay. Use a clean
Chromium context in light mode at 1×. Save the full 1440×900 viewport as
`chatgpt-desktop.png`, then resize to 390×844 and save `chatgpt-mobile.png`.
Keep the original PNGs for the review because the welcome copy can rotate.
Compare the same pair to each build with the same browser.

```sh
python -B scripts/ui-baseline/relay.py --site dist/nsh-foundation \
  --reference /tmp/relay-reference --output /tmp/relay-review
```

The report includes the reference hashes, prompt geometry, exact RGB
difference and the standard UI gate. The command exits nonzero for any
pixel mismatch. Keep Relay branding, chat history and local actions in
the full comparison. Record their differences separately from layout
regressions. Keep this review separate from NSH regression baselines.

## Standalone Web overlay interactions

Run this optional review from a disposable checkout. Package the overlay
entry once and keep the same package for both independent Chromium launches.

```sh
jq '.entry = "apps/docs/tests/ui-visual-overlays.tsx"' nsh.json > fixture-nsh.json
mv fixture-nsh.json nsh.json
scripts/docs-web.sh package --target web --out target/ui-overlay-package
git restore -- nsh.json
python -B scripts/ui-baseline/visual_fixture_web_forms.py --overlays \
  --site target/ui-overlay-package/nsh-foundation --output target/ui-overlay-review
```

The original viewport PNGs and per-pass geometry are in `first` and `repeat`.
The report verifies Dialog focus restoration, Dropdown Menu submenu keyboard
and touch navigation, and Select with Align Item enabled and disabled.
The desktop canvas is 480 × 520 to hold the menu and its submenu. The phone
capture uses the existing 390 × 844 touch viewport. Both themes must pass
their interaction checks and match by RGB pixels. This optional review does
not publish any images.

## GitHub Actions

Run **NSH UI baseline** in `csdog/nsh-foundation`. Pull requests and pushes
to `main` run Web verification against the public baseline repository with
no cross-repository secret. Each run resolves baseline `main` once. Use
`baseline_revision` to verify against a specific approved commit. Successful
runs retain counts and provenance in the job summary. Reports for failures,
captures, and candidate reviews are retained for seven days.

For candidate review select `mode=component-review`, the source branch,
exact component slug, and platform. Once approved, add `publish:<component>`
to the source PR for all planned platforms, or `publish:<platform>:<component>`
for one. The workflow on the merged source commit repeats the captures,
validates every selected candidate, and updates PNGs and indexes together
in a commit pushed directly to the baseline repository's `main`. Static
and animation publishing share a queue, with each job reading the latest
baseline before rebuilding its indexes. You can also run `mode=publish` from source `main` after approval. Store
`NSH_BASELINES_WRITE_TOKEN` in the source repository. The token needs
**Contents: Write** access to `csdog/nsh-foundation-baselines`, and its
account must be allowed to push to `main` by the baseline branch rules.

Once the source and approved static screenshots are on their main branches,
derive the verification scopes from the baseline commits using the merged
source checkout.

```bash
python scripts/ui-baseline/publish.py verify-plan "$baseline_repo" "$before" "$approved"
```

Pass each output row's `platform` and `case` to the static workflow in
`verify` mode with the returned baseline SHA. Use `device` when populated
and check that Actions ran the merged source SHA used to plan the batch.
The plan checks the component paths and every required theme and viewport.
It accepts the removal of legacy flat paths when the grouped images are
present. The managed Android Slider proof receives its own row.

To collect both upstream layout groups in one Web review job, select
`shadcn-native-content-layout-reference` as the case. The artifact keeps
both reference directories under `shadcn/`. Use a separate report output
for each group so the associated `provenance.json` stays with that group.

## Read the report

Under `target/ui-baseline/<platform>/`, open `report.md` for the case table,
`failures.md` for diagnosis, `overview.png` for side-by-side images, and
`result.json` for machine-readable evidence. Use `--output` to retain
several independent runs. Place reports from the same revision in a shared
output directory and generate the cross-platform summary there.

```sh
python scripts/ui-baseline/report.py target/ui-baseline
```

Keep the full directory with the report so all image links resolve. The
summary lists platforms that are still pending and checks the source
checkout and approved baseline SHA across the collected reports.

### Web form interaction review

In a disposable checkout, set the app entry to
`apps/docs/tests/ui-visual-form-states.tsx` in `nsh.json`. Keep the existing
Rust module and assets. Build the package once and run both browser captures
with the Chromium revision from the pinned Playwright dependency.

```bash
scripts/docs-web.sh package --target web --out target/web-form-package
python -B scripts/ui-baseline/visual_fixture_web_forms.py \
  --site target/web-form-package/nsh-foundation \
  --output target/ui-visual-fixture/web-forms
```

The desktop uses keyboard focus, typing, and selection. The phone viewport
uses Chromium touch and includes one narrow layout with the Basic Input and
Checkbox demo together. The original screenshots cover both themes, use the
entire viewport, and follow the real input assertions. The report records the
built package, renderer, Chromium arguments, state, control bounds and image
hashes. This Web form fixture uses `--disable-partial-raster` in both browser
processes. The same setting applies to the desktop Select recheck. Independent
browser processes must produce identical RGB pixels before review can pass.

For a desktop Select recheck, dispatch **NSH UI baseline** with
`platform=web`, `mode=visual-fixture`, and `case=web-form-select-recheck`.
Both independent browser sessions record the original 384 × 480 focus,
open, and selected images in both themes, with CSS transition and animation
observations. Extract `web-select-package.tar.gz` from the separate
`web-select-package` artifact and use `--site PATH/nsh-foundation --select-only`
to replay the built site without rebuilding.

If capture order affects rendering, keep the complete reports from two independent manual
runs with the same package and source. Compare the predeclared first
phase across attempts and retain the second-phase comparison for diagnosis.

```bash
python -B scripts/ui-baseline/visual_fixture_web_forms.py \
  --compare-first "$first_report" "$second_report" --output "$comparison"
```


### Web overlay interaction review

Dispatch **NSH UI baseline** with `platform=web`, `mode=visual-fixture`,
and `case=web-overlay-interactions`. Both Chromium sessions reuse a single
standalone package and save full-viewport original PNGs in both themes.

The 480 × 520 desktop canvas includes the entire Dialog and stacked menu.
The desktop uses keyboard focus restoration, submenu traversal, and Select
alignment with the chosen item. A 390 × 844 touch viewport exercises
opening a submenu, returning to the parent, and selecting an item. Open
`web-overlay-review.json` for individual interaction failures and geometry.
For a local run, set the disposable app entry to
`apps/docs/tests/ui-visual-overlays.tsx`, run the package command above, and
pass `--overlays` to the capture script.

### Android Slider touch endpoint

After approving both grouped `android/slider/slider-touch-dragged-phone-{light,dark}.png` files, run the UI baseline workflow on `main` or the fixed pre-merge branch `baseline-android-slider-managed-verify` with `mode=verify`, `platform=android`, `case=slider-touch-dragged`, `device=emulator-5554`, and the full approved `baseline_revision`. This managed-emulator run captures a new native contact for each theme and compares its final original with the normal Android static comparator.

The collector and contact proof come from source `fb25dcbb545b6288468d840db88e45c4fccf1ce2`, baseline pin `cd91dc6afc8837f79c4b0e278f8abf8019f00905`, and [the diagnostic artifact](https://github.com/csdog/nsh-foundation/actions/runs/47091068815/artifacts/15711502336), SHA-256 `dce6ce3d21428197b05bf294f1169c9fd9fd8a7fe48ff3d2d69709bdcf93bdda`. Its two independent passes each observed tick 90 while the same native contact was down and confirmed tick 90 after release. The artifact provides provenance for the collector and leaves baseline approval to the normal review process.

### Automated static checks

PR and daily jobs pin one approved tree for the entire matrix. Component
sources and examples select their owning component on every covered platform.
Shared and unclassified runtime changes select the full matrix. The daily
run starts at 18:23 UTC. Inspect the fixtures and pages jobs separately.
Use the dedicated Android Slider dispatch for its managed contact proof.
Page review against upstream and animation verification retain their own
workflows. Automatic checks have no baseline write permission.

Keep the previous PNG for every missing proof, inconsistent repeat, unexpected
crop or unresolved color change. Review both appearances against the matching
upstream state. Use a scoped publish label only for the approved component
after checking the reviewed revision. Never treat verification failure as a
request to publish. Verify the approved commit on every updated platform.

### Full Web baseline migrations

Run a Web review with case `*` on the PR and inspect every candidate before
adding the standalone label `publish:web:all-components`. This includes full
pages and interaction states. For narrower updates use the individual labels.
On a push to main the planner reads labels only from a merged main PR whose
merge SHA matches that push. A normal unlabeled push runs verification.
The batch builds Web once and validates every filename, owning component,
source revision, baseline revision and repeat capture before staging any image.
After publishing, the workflow runs Web verification against the published SHA.
For manual recovery use publish on main with platform web and component
`all-components` only after reviewing the complete commit.

### Sliding Drawer in Blocks

Open `/blocks/chatgpt` in a clean browser. The only retained input from the
phone reference is layout geometry. Use the synthetic conversation titles,
messages and profile in `apps/docs/src/blocks/chatgpt.rs`. Never check in the
source screenshot, personal identifiers, keyboard predictions or live chats.
System bars and the keyboard belong to the OS and are excluded from this
app-only fixture.

```sh
python -B scripts/ui-baseline/chatgpt.py --site dist/nsh-foundation \
  --output /tmp/chatgpt-review
```

The viewport is 392 × 853 CSS pixels at 1.5×. The page should keep its
full width as it moves 302 points to the right. Check both left corners,
the shadow, the pinned group, the active conversation and the floating
new-chat action. Enter via Blocks and use the header Theme button for dark mode.
Browser color scheme emulation alone can leave NSH in light mode. Verify
brightness in both drawer states before checking repeat captures.
The script checks repeat captures from independent browser
launches and exercises search, selection and new chat. For a subsequent
comparison, add `--reference <approved-directory>` containing the reviewed
`drawer-{light,dark}.png` and `closed-{light,dark}.png` files. Keep the
output separate from the reference. Only promote reviewed images through
the baseline workflow.

### Supplemental native state references

For unmatched states, capture the hosted shadcn examples with Playwright
Chromium and attach them to an existing aggregate report from the repo root.

```sh
python scripts/ui-baseline/capture_hosted_states.py /tmp/hosted --cases drawer-open switch-on
python scripts/ui-baseline/report.py /tmp/review --platform windows --hosted-states /tmp/hosted
```

Omit `--cases` to capture all supported states. Each theme must repeat
identically. Review the manifest URL, browser, dimensions and hashes.
Desktop Drawer uses a 1280px viewport for its right edge. The 720px example
opens from the bottom. Popover and Dropdown Menu reposition their triggers near the bottom
to test flipping. Tabs uses 480px to fit its 400px card. Other captures use 384×480.
Hosted examples can change independently of the pinned source. They supplement
human review only and never change thresholds, pass/fail results or approved PNGs.
