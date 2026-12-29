# Create on Native Shell 0.11.1

## Shareable URLs

On a 1024 × 768 touch viewport, Theme opens a bottom sheet. On a 390 × 844
phone, the compact dock opens a popover. The phone alone missed a regression
in 0.10.0. Choosing Blue could write the preset to the sheet's temporary
history entry. Closing the sheet then restored the old address, and reloading
lost Blue. A fixed 750 ms delay still failed once under build load.

[NSH #7319](https://github.com/longbridge/nsh/pull/7319) marks the
[dropdown panel as closing](https://github.com/longbridge/nsh/blob/v0.11.1/crates/nsh-base/src/popup.rs#L1138-L1141)
when selection dismisses it. That releases its Back handler during the exit
animation. The web player waits for pending history traversal before replacing
the URL. Create now schedules the update with `Duration::ZERO`, keeping the
asynchronous boundary and the checks for a reopened dialog or a stale selection.

In a Linux Chromium experiment, a test-only response override changed the
single 750 ms timer in the Create module to zero. On 0.10.0, the tablet's
address reverted 208 ms after the replacement. On 0.11.1, the page entry
returned first and the replacement followed 5 ms later. Desktop and phone
also kept the correct preset and preview when each `history.go` was delayed
by 925 ms. These timings illustrate event order in individual traces.

## Reproduce on a packaged build

With NSH CLI 0.11.1 and Chromium installed, run from the repository root.

```sh
python3 -m pip install -r scripts/ui-baseline/requirements.txt
scripts/docs-web.sh --dev
python3 scripts/ui-baseline/create_menu_regression.py --urls-only \
  --site dist/nsh-foundation --out /tmp/nsh-create-urls
```

The test uses the supplied build unchanged. Pass `--chromium /path/to/chromium`
if needed. Inspect `/tmp/nsh-create-urls/report.json` for desktop and phone
preset import, nested Preview selection, preservation of unrelated query
parameters and fragments, reload and browser Back. The mobile run also
checks the wide touch sheet. It waits for the original navigation entry
and verifies that Blue survives reload.

## Variable fonts

The [shadcn sidebar](https://ui.shadcn.com/docs/components/base/accordion)
uses Geist 500 at 12.8 px. The [default Create preview](https://ui.shadcn.com/create?base=base&preset=b0)
uses Inter 500 at 16 px for Contribution History and Payout Threshold. Both
pages use `font-variation-settings: normal`. The packaged Geist and Inter
files each expose only the `wght` axis from 100 to 900. Keep `font_weight`
so each element selects its own weight. An explicit `wght` in NSH 0.11's
`font_variation_settings` would override it.
