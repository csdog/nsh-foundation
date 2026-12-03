#!/usr/bin/env node
import { execFileSync } from "node:child_process"
import { createHash } from "node:crypto"
import { mkdir, mkdtemp, readFile, rm, writeFile } from "node:fs/promises"
import { tmpdir } from "node:os"
import { dirname, join, resolve } from "node:path"
import { pathToFileURL } from "node:url"

// The published Dropdown reference pins its runner's exact bytes. Keep form
// capture independent so adding form states never invalidates that provenance.
const [output, selection, ...extra] = process.argv.slice(2)
if (output === "--help") {
  console.log("Usage: node scripts/ui-baseline/capture_shadcn_form_reference.mjs OUTPUT [--select|--native-p5]")
  console.log("Install Chromium with playwright-core 1.62.0 first, or set PLAYWRIGHT_EXECUTABLE_PATH.")
  console.log("Set NSH_SHADCN_LOCKFILE to reuse the published reference lockfile (required with --select or --native-p5).")
  console.log("Pair references with report.py OUTPUT --shadcn-fixtures REFERENCE/shadcn/{forms,select,native-p5}.")
  process.exit(0)
}
if (!output || extra.length || (selection !== undefined && !["--select", "--native-p5"].includes(selection))) {
  throw new Error("Pass one output directory and optionally --select or --native-p5")
}
const selectOnly = selection === "--select"
const nativeP5 = selection === "--native-p5"

const revision = "0e5b2e621a9ee4cf6a604bbe6c5c0d5b70561eb4"
const viewport = { width: 384, height: 480 }
const themes = ["light", "dark"]
const formCases = nativeP5 ? {
  "radio-group-compact": { demo: "RadioGroupDemo", example: "radio-group-demo", width: 224, variant: "default", state: "compact", centered: true },
  "radio-group-disabled": { demo: "RadioGroupDisabled", example: "radio-group-disabled", width: 224, variant: "disabled", state: "initial", centered: true },
  "slider-keyboard-value-changed": { demo: "SliderDemo", example: "slider-demo", width: 320, variant: "default", state: "keyboard-value-changed" },
  "slider-disabled": { demo: "SliderDisabled", example: "slider-disabled", width: 320, variant: "disabled", state: "initial" },
  "accordion-standalone-disabled": { demo: "AccordionDisabled", example: "accordion-disabled", width: 352, variant: "disabled", state: "disabled-activation-ignored", defaultExport: true },
  "tooltip-standalone-hover-open": { demo: "TooltipDemo", example: "tooltip-demo", width: 128, variant: "default", state: "open", centered: true },
  "tooltip-standalone-keyboard-open": { demo: "TooltipDemo", example: "tooltip-demo", width: 128, variant: "default", state: "keyboard-focused", centered: true },
} : selectOnly ? {
  "select-disabled": { demo: "SelectDisabled", example: "select-disabled", width: 192, variant: "disabled", state: "initial" },
  "select-invalid": { demo: "SelectInvalid", example: "select-invalid", width: 192, variant: "invalid", state: "initial" },
} : {
  "checkbox-focused": { demo: "CheckboxBasic", example: "checkbox-basic", width: 224, variant: "basic", state: "keyboard-focused" },
  "input-disabled": { demo: "InputDisabled", example: "input-disabled", width: 320, variant: "disabled", state: "initial" },
  "select-focused": { demo: "SelectDemo", example: "select-demo", width: 192, variant: "default", state: "keyboard-focused" },
}
const uiSource = (name) => `apps/v4/registry/bases/base/ui/${name}.tsx`
const destination = resolve(output, "shadcn", selection?.slice(2) ?? "forms")
const origin = `https://raw.githubusercontent.com/shadcn-ui/ui/${revision}`
const sources = {
  ...Object.fromEntries(Object.values(formCases).map(({ example }) => [
    `${example}.tsx`, `apps/v4/examples/base/${example}.tsx`,
  ])),
  ...Object.fromEntries((nativeP5
    ? ["accordion", "button", "field", "label", "radio-group", "separator", "slider", "tooltip"]
    : ["checkbox", "field", "input", "label", "select", "separator"]).map((name) => [
    `ui/${name}.tsx`, uiSource(name),
  ])),
  "icon-placeholder.tsx": "apps/v4/app/(app)/(create)/components/icon-placeholder.tsx",
  "registry-config.ts": "apps/v4/registry/config.ts",
  "globals.css": "apps/v4/app/globals.css",
  "legacy-themes.css": "apps/v4/app/legacy-themes.css",
  "style-nova.css": "apps/v4/registry/styles/style-nova.css",
  "shadcn.css": "packages/shadcn/src/tailwind.css",
}
const dependencies = {
  react: "19.2.3", "react-dom": "19.2.3", "@base-ui/react": "1.6.0",
  "class-variance-authority": "0.7.1", cn: "0.2.4", "lucide-react": "0.474.0",
  tailwindcss: "4.3.0", "@tailwindcss/cli": "4.3.0", "tw-animate-css": "1.4.0",
  geist: "1.9.2", esbuild: "0.25.12", "playwright-core": "1.62.0",
}
const hash = (bytes) => createHash("sha256").update(bytes).digest("hex")
const publishedLock = process.env.NSH_SHADCN_LOCKFILE
const lockBytes = publishedLock ? await readFile(publishedLock) : undefined
if ((selectOnly || nativeP5) && (!lockBytes || hash(lockBytes) !== "72226e8d51b97e69f9ace05eefbf31dc24fec94104b02274ab911b4c985bd000")) {
  throw new Error(`The ${selection} reference requires the exact published lockfile`)
}
const work = await mkdtemp(join(tmpdir(), "nsh-shadcn-forms-"))
const run = (command, args) => execFileSync(command, args, { cwd: work, stdio: "inherit", timeout: 120_000 })

// Use real keyboard or pointer input to establish each state before capture.
// Record both PNG hashes so the report can validate the repeat alongside case, theme and canvas.
async function prepareNativeP5(page, name, insideCanvas) {
  const visibleBounds = async (locator) => {
    await locator.waitFor({ state: "visible" })
    const bounds = await locator.boundingBox()
    if (!insideCanvas(bounds)) throw new Error(`Incomplete ${name} subject: ${locator} ${JSON.stringify(bounds)}`)
    return bounds
  }
  const focus = (locator) => locator.evaluate((node) => node === document.activeElement)
  const requireFocus = async (locator) => {
    if (!await focus(locator)) throw new Error(`Unexpected ${name} keyboard target: ${locator}`)
  }
  const pointerAt = async (target, box) => {
    const point = { x: box.x + box.width / 2, y: box.y + box.height / 2 }
    const hitsTarget = await target.evaluate((node, { x, y }) => node.contains(document.elementFromPoint(x, y)), point)
    if (!hitsTarget) throw new Error(`Physical input misses the rendered ${name} subject: ${JSON.stringify(point)}`)
    return point
  }
  const clickPoint = async (locator, box) => {
    const { x, y } = await pointerAt(locator, box)
    await page.mouse.click(x, y)
  }
  const outside = () => page.mouse.move(viewport.width - 1, viewport.height - 1)

  if (name === "radio-group-compact" || name === "radio-group-disabled") {
    const disabled = name === "radio-group-disabled"
    const labels = disabled ? ["Disabled", "Option 2", "Option 3"] : ["Default", "Comfortable", "Compact"]
    const items = labels.map((label) => page.getByRole("radio", { name: label, exact: true }))
    const subjects = await Promise.all(items.flatMap((item, index) => [
      visibleBounds(item), visibleBounds(page.getByText(labels[index], { exact: true })),
    ]))
    const selection = async (selected) => {
      const checked = await Promise.all(items.map((item) => item.getAttribute("aria-checked")))
      if (!checked.every((value, index) => value === String(index === selected))
          || await items[0].isDisabled() !== disabled
          || await items[1].isDisabled() || await items[2].isDisabled()) {
        throw new Error(`Unexpected ${name} selection or disabled state: ${JSON.stringify(checked)}`)
      }
      return labels[selected]
    }
    const initial = await selection(1)
    if (disabled) {
      await clickPoint(items[0], subjects[0])
    } else {
      await page.keyboard.press("Tab")
      await requireFocus(items[1])
      await page.keyboard.press("ArrowDown")
      await requireFocus(items[2])
    }
    const capture = await selection(disabled ? 1 : 2)
    await outside()
    return { bounds: subjects[disabled ? 0 : 4], verification: {
      input: disabled ? ["pointer-click"] : ["Tab", "ArrowDown"], initial, capture, disabled, subjects,
    }, afterCapture: async () => {
      if (disabled) await clickPoint(items[2], subjects[4])
      else await page.keyboard.press("ArrowUp")
      return selection(disabled ? 2 : 1)
    } }
  }

  if (name === "slider-keyboard-value-changed" || name === "slider-disabled") {
    const disabled = name === "slider-disabled"
    const input = page.getByRole("slider")
    const thumb = page.locator('[data-slot="slider-thumb"]')
    const track = await visibleBounds(page.locator('[data-slot="slider-track"]'))
    const initial = disabled ? 50 : 75
    const value = async (expected) => {
      const native = await input.inputValue()
      if (native !== String(expected) || await input.getAttribute("aria-valuenow") !== String(expected)
          || await input.isDisabled() !== disabled) {
        throw new Error(`Expected ${name} value ${expected} and disabled=${disabled}, got value ${native}`)
      }
      return expected
    }
    await value(initial)
    let pointer
    if (disabled) {
      const box = await visibleBounds(thumb)
      pointer = { ...await pointerAt(page.locator('[data-slot="slider"]'), box), delta: track.width * 0.15 }
      await page.mouse.move(pointer.x, pointer.y)
      await page.mouse.down()
      await page.mouse.move(pointer.x + pointer.delta, pointer.y, { steps: 5 })
      await page.mouse.up()
    } else {
      await page.keyboard.press("Tab")
      await requireFocus(input)
      await page.keyboard.press("ArrowRight")
    }
    const capture = await value(disabled ? initial : 76)
    const bounds = await visibleBounds(thumb)
    await outside()
    return { bounds, verification: {
      input: disabled ? ["pointer-drag"] : ["Tab", "ArrowRight"], initial, capture, disabled, track, pointer,
    }, afterCapture: async () => {
      if (!disabled) await page.keyboard.press("ArrowLeft")
      return value(initial)
    } }
  }

  if (name === "accordion-standalone-disabled") {
    const labels = ["Can I access my account history?", "Premium feature information", "How do I update my email address?"]
    const items = labels.map((label) => page.getByRole("button", { name: label, exact: true }))
    for (const item of items) await visibleBounds(item)
    const region = page.getByRole("region", { name: labels[2], exact: true })
    const answer = region.getByText("You can update your email address in your account settings. You'll receive a verification email at your new address to confirm the change.", { exact: true })
    const state = async (open) => {
      const expanded = await Promise.all(items.map((item) => item.getAttribute("aria-expanded")))
      if (!expanded.every((value, index) => value === String(index === open))
          || !await items[1].isDisabled() || await items[0].isDisabled() || await items[2].isDisabled()) {
        throw new Error(`Unexpected Accordion state: ${JSON.stringify(expanded)}`)
      }
      return open === null ? null : labels[open]
    }
    const initial = await state(null)
    await page.keyboard.press("Tab")
    await requireFocus(items[0])
    await page.keyboard.press("Enter")
    const firstOpen = await state(0)
    // Base UI 1.6 uses ordinary Tab order, including its focusable disabled trigger.
    await page.keyboard.press("Tab")
    const disabledTabStop = await focus(items[1])
    if (disabledTabStop) await page.keyboard.press("Tab")
    await requireFocus(items[2])
    await page.keyboard.press("Enter")
    await state(2)
    await region.waitFor({ state: "visible" })
    // The centered fixture moves when a panel expands. Verify the hit point after settling.
    await page.evaluate(async () => {
      const finite = document.getAnimations().filter((animation) => Number.isFinite(animation.effect?.getComputedTiming().endTime))
      await Promise.allSettled(finite.map((animation) => animation.finished))
    })
    const subjects = await Promise.all(items.map(visibleBounds))
    // Nova disables pointer events on this trigger. The visible header beneath it must
    // still receive the raw click at the trigger's center, rather than an unrelated row.
    await clickPoint(items[1].locator("xpath=.."), subjects[1])
    const capture = await state(2)
    const panel = await visibleBounds(region)
    const message = await visibleBounds(answer)
    if (message.x < panel.x || message.y < panel.y
        || message.x + message.width > panel.x + panel.width || message.y + message.height > panel.y + panel.height) {
      throw new Error("Expected the complete Accordion answer inside its panel")
    }
    await outside()
    return { bounds: subjects[1], verification: {
      input: ["Tab", "Enter", ...Array(disabledTabStop ? 2 : 1).fill("Tab"), "Enter", "pointer-click-disabled"],
      initial, firstOpen, capture, disabledTabStop, subjects, panel, message,
    }, afterCapture: () => state(2) }
  }

  const keyboard = name === "tooltip-standalone-keyboard-open"
  const trigger = page.getByRole("button", { name: "Hover", exact: true })
  const tooltip = page.locator('[data-slot="tooltip-content"]').filter({ hasText: "Add to library" })
  const bounds = await visibleBounds(trigger)
  if (await tooltip.isVisible() || await focus(trigger)) throw new Error("Tooltip opened or focused before input")
  if (keyboard) await page.keyboard.press("Tab")
  else await trigger.hover()
  const popup = await visibleBounds(tooltip)
  const message = await visibleBounds(tooltip.getByText("Add to library", { exact: true }))
  const arrow = await visibleBounds(tooltip.locator(".cn-tooltip-arrow"))
  const side = await tooltip.getAttribute("data-side")
  const focused = await focus(trigger)
  if (side !== "top" || focused !== keyboard) {
    throw new Error("Expected top Tooltip with trigger focus matching the selected input")
  }
  const role = await tooltip.getAttribute("role")
  const describedBy = await trigger.getAttribute("aria-describedby")
  return { bounds, verification: { input: [keyboard ? "Tab" : "hover"], popup, message, arrow, side, focused, role, describedBy },
    afterCapture: async () => {
      if (keyboard) {
        await page.keyboard.press("Escape")
        await requireFocus(trigger)
      } else await outside()
      await tooltip.waitFor({ state: "hidden" })
      return "closed"
    } }
}

async function captureForms(browser, { viewport, themes, geist, css, script, destination, sourceSha256 }) {
  const captures = []
  for (const [name, fixture] of Object.entries(formCases)) {
    for (const theme of themes) {
      const attempts = []
      for (let round = 1; round <= 2; round++) {
        const page = await browser.newPage({
          viewport, deviceScaleFactor: 1, locale: "en-US", colorScheme: theme, reducedMotion: "reduce",
        })
        try {
          await page.setContent(`<!doctype html><html lang="en" class="style-nova${theme === "dark" ? " dark" : ""}">
            <head><meta charset="utf-8"><style>
              @font-face{font-family:Geist;src:url(data:font/woff2;base64,${geist.toString("base64")}) format("woff2");font-weight:100 900}
              body{--font-sans:Geist,sans-serif;--font-heading:Geist,sans-serif;font-family:var(--font-sans);background:var(--background);color:var(--foreground)}
              #canvas{box-sizing:border-box;width:100vw;height:100vh;padding:16px;display:grid;place-items:center}
              #root{width:100%;max-width:${fixture.width}px${fixture.centered ? ";display:grid;place-items:center" : ""}}
            </style></head><body data-fixture="${name}"><div id="canvas"><main id="root"></main></div></body></html>`)
          await page.addStyleTag({ content: css })
          await page.addScriptTag({ content: script })

          const insideCanvas = (box) => box && box.x >= 0 && box.y >= 0 && box.width > 0 && box.height > 0
            && box.x + box.width <= viewport.width && box.y + box.height <= viewport.height
          const screenshot = async () => {
            const bytes = await page.screenshot({ animations: "disabled", caret: "hide", scale: "css" })
            if (bytes.readUInt32BE(16) !== viewport.width || bytes.readUInt32BE(20) !== viewport.height) {
              throw new Error(`Unexpected PNG dimensions for ${name}`)
            }
            return bytes
          }
          if (nativeP5) {
            page.setDefaultTimeout(10_000)
            const font = await page.evaluate(async () => {
              const faces = await document.fonts.load("14px Geist")
              await document.fonts.ready
              return faces.length
            })
            if (!font) throw new Error("The pinned Geist font did not load")
            const { bounds, verification, afterCapture } = await prepareNativeP5(page, name, insideCanvas)
            const wrapper = await page.locator("#root").boundingBox()
            if (!insideCanvas(wrapper) || wrapper.width !== fixture.width
                || Math.abs(wrapper.x + wrapper.width / 2 - viewport.width / 2) > 0.5
                || Math.abs(wrapper.y + wrapper.height / 2 - viewport.height / 2) > 0.5) {
              throw new Error(`Expected complete centered ${name} fixture: ${JSON.stringify(wrapper)}`)
            }
            const bytes = await screenshot()
            verification.afterCapture = await afterCapture()
            attempts.push({ bytes, bounds, wrapper, sha256: hash(bytes), verification })
            continue
          }

          const control = name === "checkbox-focused" ? page.getByRole("checkbox", { name: "Accept terms and conditions", exact: true })
            : name === "input-disabled" ? page.getByRole("textbox", { name: "Email", exact: true })
            : page.locator('[data-slot="select-trigger"][role="combobox"]')
          await control.waitFor({ state: "visible" })
          if (selectOnly || name === "select-focused") {
            await control.locator("svg.lucide-chevron-down").waitFor({ state: "visible" })
          }
          const bounds = await control.boundingBox()
          const wrapper = await page.locator("#root").boundingBox()
          if (!insideCanvas(bounds) || !insideCanvas(wrapper)
              || wrapper.width !== fixture.width
              || Math.abs(wrapper.x + wrapper.width / 2 - viewport.width / 2) > 0.5
              || Math.abs(wrapper.y + wrapper.height / 2 - viewport.height / 2) > 0.5) {
            throw new Error(`Expected the complete ${name} fixture centered in the canvas: ${JSON.stringify({ bounds, wrapper })}`)
          }
          const font = await page.evaluate(async () => {
            const faces = await document.fonts.load("14px Geist")
            await document.fonts.ready
            return faces.length
          })
          if (!font) throw new Error("The pinned Geist font did not load")

          const checkFocus = (node) => ({
            active: node === document.activeElement, visible: node.matches(":focus-visible"),
          })
          const listbox = page.getByRole("listbox")
          const verification = {}
          const checkSelect = async (value) => {
            const state = {
              value: (await control.innerText()).trim(),
              disabled: await control.isDisabled(),
              expanded: await control.getAttribute("aria-expanded"),
              invalid: await control.getAttribute("aria-invalid"),
              focus: await control.evaluate(checkFocus),
              popupVisible: await listbox.isVisible(),
            }
            const invalid = name === "select-invalid"
            const disabled = name === "select-disabled"
            if (state.value !== value || state.disabled !== disabled || state.expanded !== "false" || state.popupVisible
                || (state.invalid === "true") !== invalid || (!invalid && state.focus.active)) {
              throw new Error(`Unexpected ${name} state: ${JSON.stringify(state)}`)
            }
            if (invalid) {
              const field = page.locator('[data-slot="field"][data-invalid]')
              const label = field.getByText("Fruit", { exact: true })
              const error = field.getByText("Please select a fruit.", { exact: true })
              if (!insideCanvas(await label.boundingBox()) || !insideCanvas(await error.boundingBox())) {
                throw new Error("Expected the full Fruit label and validation feedback in the canvas")
              }
              state.label = await label.innerText()
              state.feedback = await error.innerText()
            }
            return state
          }
          const checkState = async () => {
            if (name === "input-disabled") {
              if (!await control.isDisabled() || await control.getAttribute("type") !== "email" || await control.inputValue() !== ""
                  || !insideCanvas(await page.getByText("This field is currently disabled.", { exact: true }).boundingBox())) {
                throw new Error("Expected the complete disabled Email field with empty value and visible help")
              }
            } else if (name === "checkbox-focused") {
              if (await control.getAttribute("aria-checked") !== "false") throw new Error("Expected the Basic checkbox unchecked")
            } else if (await control.getAttribute("aria-expanded") !== "false" || (await control.innerText()).trim() !== "Select a fruit") {
              throw new Error("Expected the closed Fruit select with its placeholder")
            }
          }
          await checkState()
          if ((await control.evaluate(checkFocus)).active) throw new Error("Fixture stole focus before input")
          if (selectOnly) {
            verification.initial = await checkSelect("Select a fruit")
            if (name === "select-disabled") {
              await page.mouse.click(bounds.x + bounds.width / 2, bounds.y + bounds.height / 2)
              verification.afterClick = await checkSelect("Select a fruit")
              await page.keyboard.press("Tab")
              await page.keyboard.press("ArrowDown")
              verification.afterKeyboard = await checkSelect("Select a fruit")
            }
          } else if (name === "input-disabled") {
            await page.mouse.click(bounds.x + bounds.width / 2, bounds.y + bounds.height / 2)
            await page.keyboard.press("x")
            if ((await control.evaluate(checkFocus)).active) throw new Error("Disabled Email accepted focus")
          } else {
            await page.keyboard.press("Tab")
            const focus = await control.evaluate(checkFocus)
            if (!focus.active || !focus.visible) throw new Error(`The first Tab did not visibly focus ${name}`)
          }
          await checkState()
          await page.mouse.move(viewport.width - 1, viewport.height - 1)
          const bytes = await screenshot()
          if (name === "select-invalid") {
            await page.mouse.click(bounds.x + bounds.width / 2, bounds.y + bounds.height / 2)
            await listbox.waitFor({ state: "visible" })
            verification.expandedAfterClick = await control.getAttribute("aria-expanded")
            if (verification.expandedAfterClick !== "true") throw new Error("Click did not expand the invalid Select")
            await listbox.getByRole("option", { name: "Banana", exact: true }).click()
            await listbox.waitFor({ state: "hidden" })
            await control.getByText("Banana", { exact: true }).waitFor({ state: "visible" })
            verification.afterSelection = await checkSelect("Banana")
          } else if (name === "checkbox-focused") {
            await page.keyboard.press("Space")
            if (await control.getAttribute("aria-checked") !== "true") throw new Error("Space did not activate the focused checkbox")
          } else if (name === "select-focused") {
            await page.keyboard.press("ArrowDown")
            await page.getByRole("option", { name: "Banana", exact: true }).waitFor({ state: "visible" })
          }
          attempts.push({ bytes, bounds, wrapper, sha256: hash(bytes), verification })
        } finally {
          await page.close()
        }
      }
      const [first, repeat] = attempts
      const image = `${name}-${theme}.png`
      await writeFile(join(destination, image), first.bytes)
      const repeatMatches = first.bytes.equals(repeat.bytes)
      const repeatImage = repeatMatches && !selectOnly && !nativeP5 ? image : `${name}-${theme}-repeat.png`
      if (repeatImage !== image) await writeFile(join(destination, repeatImage), repeat.bytes)
      captures.push({ case: name, theme, variant: fixture.variant, state: fixture.state,
        example: `https://github.com/shadcn-ui/ui/blob/${revision}/apps/v4/examples/base/${fixture.example}.tsx`,
        image, sha256: first.sha256, repeatImage, repeatSha256: repeat.sha256, repeatMatches,
        bounds: first.bounds, wrapper: first.wrapper, repeatBounds: repeat.bounds, repeatWrapper: repeat.wrapper,
        ...((selectOnly || nativeP5) && { verification: [first.verification, repeat.verification] }) })
    }
  }
  const lock = await readFile(join(work, "package-lock.json"))
  await writeFile(join(destination, "package-lock.json"), lock)
  await writeFile(join(destination, "provenance.json"), JSON.stringify({
    ...((selectOnly || nativeP5) && { schemaVersion: 1, fixtureGroup: selection.slice(2) }),
    sourceRevision: revision, sourceSha256, browser: browser.version(), node: process.version,
    style: "base-nova", iconLibrary: "lucide", viewport, deviceScaleFactor: 1, locale: "en-US",
    reducedMotion: "reduce", comparison: "upstream visual reference",
    dependencies, packageLockSha256: hash(lock), fontSha256: hash(geist),
    runnerSha256: hash(await readFile(new URL(import.meta.url))), captures,
  }, null, 2) + "\n")
}

try {
  const sourceSha256 = {}
  for (const [file, upstreamPath] of Object.entries(sources)) {
    const contents = execFileSync("curl", ["-fsSL", "--max-time", "20", `${origin}/${upstreamPath}`], { timeout: 25_000 })
    sourceSha256[upstreamPath] = hash(contents)
    await mkdir(join(work, dirname(file)), { recursive: true })
    await writeFile(join(work, file), contents)
  }
  const config = await readFile(join(work, "registry-config.ts"), "utf8")
  const nova = config.match(/name: "base-nova",[^}]+\}/)?.[0]
  if (!["base: \"base\"", "style: \"nova\"", "iconLibrary: \"lucide\"", "font: \"geist\""]
    .every((setting) => nova?.includes(setting))) {
    throw new Error("The pinned Base Nova preset did not supply the expected Lucide and Geist configuration")
  }

  await writeFile(join(work, "package.json"), JSON.stringify({ name: "nsh-shadcn-dropdown-reference", private: true, dependencies }))
  if (lockBytes) await writeFile(join(work, "package-lock.json"), lockBytes)
  run("npm", [publishedLock ? "ci" : "install", "--cache", join(work, "npm-cache"), "--no-audit", "--no-fund"])

  const globals = await readFile(join(work, "globals.css"), "utf8")
  if (!globals.includes('@import "shadcn/tailwind.css";')) throw new Error("Unexpected pinned Tailwind import")
  await writeFile(join(work, "globals.css"), globals.replace(
    '@import "shadcn/tailwind.css";', '@import "./shadcn.css";\n@import "./style-nova.css";',
  ))
  await writeFile(join(work, "main.tsx"), `
    import { createRoot } from "react-dom/client"
    ${[...new Set(Object.values(formCases).map(({ demo, example, defaultExport }) =>
      `import ${defaultExport ? demo : `{ ${demo} }`} from "./${example}"`,
    ))].join("\n")}
    const fixtures = { ${Object.entries(formCases).map(([name, { demo }]) => `"${name}": ${demo}`).join(", ")} }
    const Component = fixtures[document.body.dataset.fixture]
    createRoot(document.getElementById("root")!).render(<Component />)
  `)
  // Keep the upstream selector. The standalone wrapper fixes the same preset
  // without Next.js routing and uses the actual version-pinned Lucide SVGs.
  await writeFile(join(work, "icon-config.ts"), 'export function useDesignSystemSearchParams() { return [{ iconLibrary: "lucide" }] }\n')
  await writeFile(join(work, "icon-lucide.tsx"), `
    import { CheckIcon, ChevronRightIcon, ChevronDownIcon, ChevronUpIcon } from "lucide-react"
    const icons = { CheckIcon, ChevronRightIcon, ChevronDownIcon, ChevronUpIcon }
    export function IconLucide({ name, ...props }) {
      const Icon = icons[name]
      if (!Icon) throw new Error("Unexpected Lucide icon: " + name)
      return <Icon {...props} />
    }
  `)
  const otherLibraries = ["Tabler", "Hugeicons", "Phosphor", "Remixicon"]
  await writeFile(join(work, "other-icons.ts"), otherLibraries.map((library) => (
    `export function Icon${library}() { throw new Error("Unexpected non-Nova icon library: ${library}") }`
  )).join("\n"))
  run("node_modules/.bin/esbuild", [
    "main.tsx", "--bundle", "--jsx=automatic", "--outfile=preview.js",
    "--alias:@/styles/base-nova/ui=./ui",
    "--alias:@/registry/bases/base/ui=./ui",
    "--alias:@/app/(create)/components/icon-placeholder=./icon-placeholder.tsx",
    "--alias:@/app/(app)/(create)/lib/search-params=./icon-config.ts",
    "--alias:@/registry/icons/icon-lucide=./icon-lucide.tsx",
    ...otherLibraries.map((library) => `--alias:@/registry/icons/icon-${library.toLowerCase()}=./other-icons.ts`),
  ])
  run("node_modules/.bin/tailwindcss", ["-i", "globals.css", "-o", "preview.css"])

  const geist = await readFile(join(work, "node_modules/geist/dist/fonts/geist-sans/Geist-Variable.woff2"))
  const css = await readFile(join(work, "preview.css"), "utf8")
  const script = await readFile(join(work, "preview.js"), "utf8")
  const { chromium } = await import(pathToFileURL(join(work, "node_modules/playwright-core/index.mjs")))
  await mkdir(destination, { recursive: true })
  const browser = await chromium.launch({ executablePath: process.env.PLAYWRIGHT_EXECUTABLE_PATH })
  try {
    await captureForms(browser, { viewport, themes, geist, css, script, destination, sourceSha256 })
    console.log(destination)
  } finally {
    await browser.close()
  }
} finally {
  await rm(work, { recursive: true, force: true })
}
