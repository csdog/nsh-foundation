#!/usr/bin/env node
import { execFileSync } from "node:child_process"
import { createHash } from "node:crypto"
import { mkdir, mkdtemp, readFile, rm, writeFile } from "node:fs/promises"
import { tmpdir } from "node:os"
import { dirname, join, resolve } from "node:path"
import { fileURLToPath, pathToFileURL } from "node:url"

// The published Dropdown reference pins its runner's exact bytes. Keep form
// capture independent so adding form states never invalidates that provenance.
const [output, selection, ...extra] = process.argv.slice(2)
if (output === "--help") {
  console.log("Usage: node scripts/ui-baseline/capture_shadcn_form_reference.mjs OUTPUT [--select|--native-p5|--native-components|--native-surfaces|--native-search|--native-details|--native-content|--native-layout]")
  console.log("Install Chromium with playwright-core 1.62.0 first, or set PLAYWRIGHT_EXECUTABLE_PATH.")
  console.log("Set NSH_SHADCN_LOCKFILE to reuse the published reference lockfile (required with a fixture selection).")
  console.log("Pair references with report.py OUTPUT --shadcn-fixtures REFERENCE/shadcn/{forms,select,native-p5,native-components,native-surfaces,native-search,native-details,native-content,native-layout}.")
  process.exit(0)
}
if (!output || extra.length || (selection !== undefined && !["--select", "--native-p5", "--native-components", "--native-surfaces", "--native-search", "--native-details", "--native-content", "--native-layout"].includes(selection))) {
  throw new Error("Pass one output directory and optionally --select, --native-p5, --native-components, --native-surfaces, --native-search, --native-details, --native-content, or --native-layout")
}
const selectOnly = selection === "--select"
const nativeP5 = selection === "--native-p5"
const nativeComponents = selection === "--native-components"
const nativeSurfaces = selection === "--native-surfaces"
const nativeSearch = selection === "--native-search"
const nativeDetails = selection === "--native-details"
const nativeContent = selection === "--native-content"
const nativeLayout = selection === "--native-layout"
const generatedSkeletonSha = "144c2ce403e0099393a7b80a1b384de04e0b4e0c3cb01fd300c44b6761c27df1"
const verifiedRepeats = selectOnly || nativeP5 || nativeComponents || nativeSurfaces || nativeSearch || nativeDetails || nativeContent || nativeLayout

const revision = "0e5b2e621a9ee4cf6a604bbe6c5c0d5b70561eb4"
const viewport = { width: 384, height: 480 }
const themes = ["light", "dark"]
const formCases = nativeLayout ? {
  "aspect-ratio-landscape": { demo: "AspectRatioDemo", example: "aspect-ratio-demo", width: 352, variant: "default", state: "landscape", defaultExport: true },
  "empty-projects": { demo: "EmptyDemo", example: "empty-demo", width: 352, variant: "default", state: "initial", defaultExport: true },
  "spinner-payment-reduced": { demo: "SpinnerDemo", example: "spinner-demo", width: 320, variant: "default", state: "reduced-motion", centered: true },
  "table-footer-initial": { demo: "TableFooterExample", example: "table-footer", width: 352, variant: "footer", state: "initial" },
  "typography-heading-two": { demo: "TypographyH2", example: "typography-h2", width: 352, variant: "h2", state: "initial" },
} : nativeContent ? {
  "button-group-compact": { demo: "ButtonGroupDemo", example: "button-group-demo", width: 352, variant: "default", state: "initial", defaultExport: true, centered: true },
  "item-outline-initial": { demo: "ItemDemo", example: "item-demo", width: 352, variant: "default", state: "initial" },
  "label-terms-unchecked": { demo: "LabelDemo", example: "label-demo", width: 352, variant: "default", state: "initial", defaultExport: true, centered: true },
  "native-select-status-placeholder": { demo: "NativeSelectDemo", example: "native-select-demo", width: 160, variant: "default", state: "initial", defaultExport: true, centered: true },
  "pagination-page-two": { demo: "PaginationDemo", example: "pagination-demo", width: 352, variant: "default", state: "initial", defaultExport: true },
  "skeleton-person-static": { demo: "SkeletonDemo", example: "skeleton-demo", width: 314, variant: "default", state: "initial" },
} : nativeDetails ? {
  "alert-destructive": { demo: "AlertDestructive", example: "alert-destructive", width: 352, variant: "destructive", state: "initial", defaultExport: true },
  "badge-variants": { demo: "BadgeVariants", example: "badge-variants", width: 352, variant: "variants", state: "initial", centered: true },
  "breadcrumb-basic": { demo: "BreadcrumbBasic", example: "breadcrumb-basic", width: 352, variant: "basic", state: "initial", centered: true },
  "card-small": { demo: "CardSmall", example: "card-small", width: 320, variant: "small", state: "initial" },
  "kbd-demo": { demo: "KbdDemo", example: "kbd-demo", width: 352, variant: "default", state: "initial", defaultExport: true, centered: true },
  "separator-demo": { demo: "SeparatorDemo", example: "separator-demo", width: 352, variant: "default", state: "initial", defaultExport: true },
} : nativeSurfaces ? {
  "sheet-no-close-button-open": { demo: "SheetNoCloseButton", example: "sheet-no-close-button", width: 320, variant: "no-close-button", state: "open", defaultExport: true, centered: true },
  "scroll-area-keyboard-scrolled": { demo: "ScrollAreaDemo", example: "scroll-area-demo", width: 192, variant: "default", state: "keyboard-scrolled", centered: true },
  "menubar-keyboard-open": { demo: "MenubarDemo", example: "menubar-demo", width: 320, variant: "default", state: "keyboard-open", defaultExport: true, top: true, centered: true },
  "toast-visible": { demo: "ToastDemo", example: "toast-demo", width: 320, variant: "default", state: "visible", centered: true },
} : nativeSearch ? {
  "input-otp-controlled-edited": { demo: "InputOTPControlled", example: "input-otp-controlled", width: 320, variant: "controlled", state: "edited", defaultExport: true, centered: true },
  "combobox-filtered": { demo: "ComboboxAutoHighlight", example: "combobox-auto-highlight", width: 320, variant: "default", state: "filtered" },
} : nativeComponents ? {
  "collapsible-open": { demo: "CollapsibleDemo", example: "collapsible-demo", width: 350, variant: "default", state: "open", defaultExport: true },
  "toggle-group-bold": { demo: "ToggleGroupDemo", example: "toggle-group-demo", width: 320, variant: "default", state: "bold", centered: true },
  "progress-label": { demo: "ProgressWithLabel", example: "progress-label", width: 352, variant: "label", state: "initial" },
  "alert-dialog-standalone-open": { demo: "AlertDialogDemo", example: "alert-dialog-demo", width: 320, variant: "default", state: "open", defaultExport: true, centered: true },
  "context-menu-standalone-open": { demo: "ContextMenuDemo", example: "context-menu-demo", width: 320, variant: "default", state: "open", top: true, centered: true },
  "hover-card-standalone-open": { demo: "HoverCardDemo", example: "hover-card-demo", width: 320, variant: "default", state: "open", defaultExport: true, centered: true },
} : nativeP5 ? {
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
  ...Object.fromEntries((nativeLayout
    ? ["aspect-ratio", "button", "empty", "item", "separator", "spinner", "table"]
    : nativeContent
    ? ["button", "button-group", "checkbox", "dropdown-menu", "item", "label", "native-select", "pagination", "separator", "skeleton"]
    : nativeDetails
    ? ["alert", "badge", "breadcrumb", "button", "card", "kbd", "separator"]
    : nativeSurfaces
    ? ["button", "dropdown-menu", "menubar", "scroll-area", "separator", "sheet", "toast"]
    : nativeSearch ? ["button", "combobox", "input", "input-group", "input-otp", "textarea"]
    : nativeComponents ? ["alert-dialog", "avatar", "button", "collapsible", "context-menu", "hover-card", "progress", "toggle", "toggle-group"]
    : nativeP5 ? ["accordion", "button", "field", "label", "radio-group", "separator", "slider", "tooltip"]
    : ["checkbox", "field", "input", "label", "select", "separator"]).map((name) => [
    `ui/${name}.tsx`, uiSource(name),
  ])),
  "icon-placeholder.tsx": "apps/v4/app/(app)/(create)/components/icon-placeholder.tsx",
  "registry-config.ts": "apps/v4/registry/config.ts",
  "globals.css": "apps/v4/app/globals.css",
  "legacy-themes.css": "apps/v4/app/legacy-themes.css",
  "style-nova.css": "apps/v4/registry/styles/style-nova.css",
  "shadcn.css": "packages/shadcn/src/tailwind.css",
  ...((nativeSearch || nativeLayout) && { "upstream-pnpm-lock.yaml": "pnpm-lock.yaml" }),
}
const dependencies = {
  react: "19.2.3", "react-dom": "19.2.3", "@base-ui/react": "1.6.0",
  "class-variance-authority": "0.7.1", cn: "0.2.4", "lucide-react": "0.474.0",
  tailwindcss: "4.3.0", "@tailwindcss/cli": "4.3.0", "tw-animate-css": "1.4.0",
  geist: "1.9.2", esbuild: "0.25.12", "playwright-core": "1.62.0",
}
const hash = (bytes) => createHash("sha256").update(bytes).digest("hex")
const publishedLock = process.env.NSH_SHADCN_LOCKFILE
const baseLockBytes = publishedLock ? await readFile(publishedLock) : undefined
const publishedLockHash = "72226e8d51b97e69f9ace05eefbf31dc24fec94104b02274ab911b4c985bd000"
const searchLockHash = "bfb36f797e735cda7b4773dd7df4eef375b45b5189928691a2caf7b1024e5d25"
const layoutLockHash = "efd8f53bfe45f413394aee0661bceb958464bbd35355c7e3e8e4f94691ebbdb5"
const layoutPatchHash = "e6691cb73dfec070deaa85b739a54eac3cf54ace435ad63addd0b23213a0feac"
const layoutPhotoHash = "82a889804014e7d2669ca3ccb9a0d44985c08dfacafb719195d97de423d25cc3"
const tablerVersion = "3.34.1"
const tabler = {
  "@tabler/icons": "sha512-9gTnUvd7Fd/DmQgr3MKY+oJLa1RfNsQo8c/ir3TJAWghOuZXodbtbVp0QBY2DxWuuvrSZFys0HEbv1CoiI5y6A==",
  "@tabler/icons-react": "sha512-Ld6g0NqOO05kyyHsfU8h787PdHBm7cFmOycQSIrGp45XcXYDuOK2Bs0VC4T2FWSKZ6bx5g04imfzazf/nqtk1A==",
}
const layoutModuleHashes = {
  button: "b27aaeff37aa03bf1656a565606c530187c43e9fba8021066cccd882645d1733",
  empty: "4c1df11ff88f54b5216c2bae80e281589dfa8c3d49cfd3aa2e56b9957a146bc2",
  item: "66312d5cdc776b1ef098f8d103690393ff8047c75e3a9b36d3d0f7fe19aa33b4",
  table: "2d7e0e5c842e2dec73ddbec610b2ae57629c92f7e52a1dd8f5d2cca86113339c",
}
const otpIntegrity = "sha512-l3jWwYNvrEa6NTCt7BECfCm48GvwuZzkoeG3gBL2w4CHeOXW3eKFmf9UNYkNfYc3mxMrthMnxjIE07MT0zLBQA=="
if (verifiedRepeats && (!baseLockBytes || hash(baseLockBytes) !== publishedLockHash)) {
  throw new Error(`The ${selection} reference requires the exact published lockfile`)
}
let lockBytes = baseLockBytes
const installedDependencies = {
  ...dependencies,
  ...(nativeSearch && { "input-otp": "1.4.2" }),
  ...(nativeLayout && { "@tabler/icons-react": tablerVersion }),
}
if (nativeSearch) {
  // Input OTP is the only new package. It shares the already pinned React peers.
  const lock = JSON.parse(baseLockBytes)
  lock.packages[""].dependencies["input-otp"] = "1.4.2"
  const reactPeer = "^16.8 || ^17.0 || ^18.0 || ^19.0.0 || ^19.0.0-rc"
  lock.packages["node_modules/input-otp"] = {
    version: "1.4.2",
    resolved: "https://registry.npmjs.org/input-otp/-/input-otp-1.4.2.tgz",
    integrity: otpIntegrity,
    license: "MIT",
    peerDependencies: { react: reactPeer, "react-dom": reactPeer },
  }
  lockBytes = Buffer.from(JSON.stringify(lock, null, 2) + "\n")
  if (hash(lockBytes) !== searchLockHash) throw new Error("Unexpected derived Input OTP fixture lockfile")
}
if (nativeLayout) {
  const lock = JSON.parse(baseLockBytes)
  lock.packages[""].dependencies["@tabler/icons-react"] = tablerVersion
  for (const [name, integrity] of Object.entries(tabler)) {
    lock.packages[`node_modules/${name}`] = {
      version: tablerVersion,
      resolved: `https://registry.npmjs.org/${name}/-/${name.split("/")[1]}-${tablerVersion}.tgz`,
      integrity,
      ...(name === "@tabler/icons-react" && {
        dependencies: { "@tabler/icons": tablerVersion }, peerDependencies: { react: ">= 16" },
      }),
    }
  }
  lockBytes = Buffer.from(JSON.stringify(lock, null, 2) + "\n")
  if (hash(lockBytes) !== layoutLockHash) throw new Error("Unexpected derived layout fixture lockfile")
}
const work = await mkdtemp(join(tmpdir(), "nsh-shadcn-forms-"))
const run = (command, args) => execFileSync(command, args, { cwd: work, stdio: "inherit", timeout: 120_000 })

// Use real keyboard or pointer input to establish each state before capture.
// Record both PNG hashes so the report can validate the repeat alongside case, theme and canvas.
async function prepareNativeSearch(page, name, insideCanvas) {
  const visibleBounds = async (target) => {
    await target.waitFor({ state: "visible" })
    const bounds = await target.boundingBox()
    if (!insideCanvas(bounds)) {
      throw new Error(`Incomplete ${name} subject: ${target} ${JSON.stringify(bounds)}`)
    }
    return bounds
  }

  if (name === "input-otp-controlled-edited") {
    const input = page.locator('input[data-slot="input-otp"]')
    const group = page.locator('[data-slot="input-otp-group"]')
    const slots = group.locator('[data-slot="input-otp-slot"]')
    const entered = (code) => page.getByText(`You entered: ${code}`, { exact: true })
    const bounds = await visibleBounds(group)
    if (await slots.count() !== 6 || await input.inputValue() !== "") {
      throw new Error("Expected an empty controlled six-digit OTP")
    }
    for (const slot of await slots.all()) await visibleBounds(slot)
    await page.getByText("Enter your one-time password.", { exact: true }).waitFor({ state: "visible" })
    await input.focus()
    await input.pressSequentially("1234")
    await entered("1234").waitFor({ state: "visible" })
    if (await input.inputValue() !== "1234") throw new Error("OTP did not accept the original four digits")
    await input.press("Backspace")
    await entered("1234").waitFor({ state: "hidden" })
    await group.evaluate(async (element) => {
      const paint = () => new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve)))
      await paint()
      // The earlier slots also transition when focus passes through them.
      const finite = element.getAnimations({ subtree: true })
        .filter((animation) => animation.effect?.getTiming().iterations !== Infinity)
      await Promise.allSettled(finite.map((animation) => animation.finished))
      await paint()
    })
    const verify = async () => {
      await visibleBounds(entered("123"))
      const digits = await slots.allTextContents()
      const activeSlots = await slots.evaluateAll((elements) => elements.flatMap((element, index) =>
        element.getAttribute("data-active") === "true" ? [index] : []))
      const value = await input.inputValue()
      const focused = await input.evaluate((element) => element === document.activeElement)
      if (value !== "123" || JSON.stringify(digits) !== JSON.stringify(["1", "2", "3", "", "", ""]) || !focused) {
        throw new Error(`Unexpected edited OTP: ${JSON.stringify({ digits, activeSlots, value, focused })}`)
      }
      return { value, digits, activeSlots, focused, feedback: "You entered: 123" }
    }
    return { bounds, verification: { input: "type,Backspace", entered: "1234", ...(await verify()) }, afterCapture: verify }
  }

  if (name === "combobox-filtered") {
    const input = page.getByRole("combobox")
    const list = page.getByRole("listbox")
    const option = list.getByRole("option", { name: "Nuxt.js", exact: true })
    await visibleBounds(input)
    await list.waitFor({ state: "hidden" })
    if (await input.inputValue() !== "") throw new Error("Expected an empty framework Combobox")
    await input.focus()
    await input.pressSequentially("Nu")
    await option.waitFor({ state: "visible" })
    const bounds = await visibleBounds(list)
    const item = await visibleBounds(option)
    const optionId = await option.getAttribute("id")
    if (item.x < bounds.x - 0.5 || item.y < bounds.y - 0.5
        || item.x + item.width > bounds.x + bounds.width + 0.5 || item.y + item.height > bounds.y + bounds.height + 0.5
        || await input.inputValue() !== "Nu" || await input.getAttribute("aria-expanded") !== "true"
        || await list.getByRole("option").count() !== 1 || !await option.isEnabled()
        || !optionId || await input.getAttribute("aria-activedescendant") !== optionId) {
      throw new Error("Expected an expanded Combobox with Nuxt.js as the single enabled, highlighted match")
    }
    return { bounds, verification: { input: "type", query: "Nu", expanded: true, options: ["Nuxt.js"], highlighted: "Nuxt.js" },
      afterCapture: async () => {
        await input.press("Enter")
        await list.waitFor({ state: "hidden" })
        if (await input.inputValue() !== "Nuxt.js" || await input.getAttribute("aria-expanded") !== "false") {
          throw new Error("Enter did not select Nuxt.js and close the Combobox")
        }
        return { selected: "Nuxt.js", expanded: false }
      } }
  }

  throw new Error(`Unexpected native-search reference: ${name}`)
}

async function prepareNativeComponents(page, name, insideCanvas) {
  const visibleBounds = async (locator, container) => {
    await locator.waitFor({ state: "visible" })
    const bounds = await locator.boundingBox()
    if (!insideCanvas(bounds) || (container && (bounds.x < container.x - 0.5 || bounds.y < container.y - 0.5
        || bounds.x + bounds.width > container.x + container.width + 0.5
        || bounds.y + bounds.height > container.y + container.height + 0.5))) {
      throw new Error(`Incomplete ${name} subject: ${locator} ${JSON.stringify({ bounds, container })}`)
    }
    return bounds
  }
  const button = (label) => page.getByRole("button", { name: label, exact: true })
  const slot = (item) => page.locator(`[data-slot="${item}"]`)
  const settlePopup = async (popup) => {
    await popup.waitFor({ state: "visible" })
    await popup.evaluate(async (element) => {
      await new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve)))
      const animations = element.getAnimations({ subtree: true })
        .filter((animation) => animation.effect?.getTiming().iterations !== Infinity)
      await Promise.allSettled(animations.map((animation) => animation.finished))
    })
  }

  switch (name) {
    case "collapsible-open": {
      const trigger = button("Toggle details")
      const details = slot("collapsible-content")
      const requireExpanded = async (open) => {
        if (await trigger.getAttribute("aria-expanded") !== String(open)) {
          throw new Error(`Expected the collapsible trigger to be ${open ? "expanded" : "collapsed"}`)
        }
      }
      await visibleBounds(trigger)
      await requireExpanded(false)
      await details.waitFor({ state: "hidden" })
      await trigger.click()
      await details.waitFor({ state: "visible" })
      await requireExpanded(true)
      const bounds = await visibleBounds(details)
      for (const text of ["Shipping address", "100 Market St, San Francisco", "Items", "2x Studio Headphones"]) {
        await visibleBounds(details.getByText(text, { exact: true }), bounds)
      }
      return { bounds, verification: { input: "click", expanded: true }, afterCapture: async () => {
        await trigger.click()
        await details.waitFor({ state: "hidden" })
        await requireExpanded(false)
        return { expanded: false }
      } }
    }
    case "toggle-group-bold": {
      const controls = ["Toggle bold", "Toggle italic", "Toggle strikethrough"].map(button)
      const group = slot("toggle-group")
      const bounds = await visibleBounds(group)
      for (const target of controls) await visibleBounds(target, bounds)
      const checkPressed = async (bold) => {
        const pressed = await Promise.all(controls.map((target) => target.getAttribute("aria-pressed")))
        if (pressed.join(",") !== `${bold},false,false`) {
          throw new Error(`Unexpected Toggle Group pressed states: ${pressed}`)
        }
        return pressed
      }
      await checkPressed(false)
      await controls[0].click()
      const pressed = await checkPressed(true)
      return { bounds, verification: { input: "click", pressed }, afterCapture: async () => {
        await controls[0].click()
        return { pressed: await checkPressed(false) }
      } }
    }
    case "progress-label": {
      const progress = page.getByRole("progressbar", { name: "Upload progress", exact: true })
      const bounds = await visibleBounds(progress)
      await visibleBounds(slot("progress-label"), bounds)
      await visibleBounds(slot("progress-value"), bounds)
      const measure = async () => {
        const track = await visibleBounds(slot("progress-track"), bounds)
        const fill = await visibleBounds(slot("progress-indicator"), track)
        const value = await progress.getAttribute("aria-valuenow")
        const text = (await slot("progress-value").innerText()).trim()
        if (value !== "56" || text !== "56%" || Math.abs(fill.width / track.width - 0.56) > 0.01) {
          throw new Error(`Unexpected progress value or fill: ${value}, ${text}, ${fill.width}/${track.width}`)
        }
        return { value, text, fillWidth: fill.width, trackWidth: track.width }
      }
      return { bounds, verification: await measure(), afterCapture: measure }
    }
    case "alert-dialog-standalone-open": {
      const trigger = button("Show Dialog")
      const dialog = page.getByRole("alertdialog", { name: "Are you absolutely sure?", exact: true })
      await visibleBounds(trigger)
      await dialog.waitFor({ state: "hidden" })
      await trigger.click()
      await settlePopup(dialog)
      const bounds = await visibleBounds(dialog)
      await visibleBounds(slot("alert-dialog-title"), bounds)
      await visibleBounds(slot("alert-dialog-description"), bounds)
      await visibleBounds(dialog.getByRole("button", { name: "Cancel", exact: true }), bounds)
      await visibleBounds(dialog.getByRole("button", { name: "Continue", exact: true }), bounds)
      await visibleBounds(slot("alert-dialog-overlay"))
      return { bounds, verification: { input: "click", modal: true }, afterCapture: async () => {
        await dialog.getByRole("button", { name: "Cancel", exact: true }).click()
        await dialog.waitFor({ state: "hidden" })
        return { dismissedBy: "Cancel" }
      } }
    }
    case "context-menu-standalone-open": {
      const trigger = slot("context-menu-trigger")
      const menu = page.getByRole("menu")
      const triggerBounds = await visibleBounds(trigger)
      await menu.waitFor({ state: "hidden" })
      await trigger.click({ button: "right" })
      await settlePopup(menu)
      const bounds = await visibleBounds(menu)
      const item = (name) => menu.getByRole("menuitem", { name })
      const checkbox = (name) => menu.getByRole("menuitemcheckbox", { name, exact: true })
      const radio = (name) => menu.getByRole("menuitemradio", { name, exact: true })
      const forward = item(/^Forward\b/)
      const bookmarks = checkbox("Show Bookmarks")
      const fullURLs = checkbox("Show Full URLs")
      const pedro = radio("Pedro Duarte")
      const colm = radio("Colm Tuite")
      for (const locator of [
        item(/^Back\b/), forward, item(/^Reload\b/), item("More Tools"),
        bookmarks, fullURLs, menu.getByText("People", { exact: true }), pedro, colm,
      ]) {
        await visibleBounds(locator, bounds)
      }
      if (!await forward.isDisabled() || await bookmarks.getAttribute("aria-checked") !== "true"
          || await fullURLs.getAttribute("aria-checked") !== "false" || await pedro.getAttribute("aria-checked") !== "true"
          || await colm.getAttribute("aria-checked") !== "false") {
        throw new Error("Unexpected default Context Menu item state")
      }
      return { bounds, verification: { input: "right-click", triggerBounds, forwardDisabled: true, lastItem: "Colm Tuite" },
        afterCapture: async () => {
          await page.keyboard.press("Escape")
          await menu.waitFor({ state: "hidden" })
          return { dismissedBy: "Escape" }
        } }
    }
    case "hover-card-standalone-open": {
      const trigger = button("Hover Here")
      const card = slot("hover-card-content")
      await visibleBounds(trigger)
      await card.waitFor({ state: "hidden" })
      await trigger.hover()
      await settlePopup(card)
      const bounds = await visibleBounds(card)
      for (const text of ["@nextjs", "The React Framework – created and maintained by @vercel.", "Joined December 2021"]) {
        await visibleBounds(card.getByText(text, { exact: true }), bounds)
      }
      if (await trigger.evaluate((element) => element === document.activeElement)) {
        throw new Error("The Hover Card opened with keyboard focus")
      }
      return { bounds, verification: { input: "hover", focused: false }, afterCapture: async () => {
        await card.hover()
        // Observe the card after the upstream trigger’s 100 ms close delay.
        await page.waitForTimeout(150)
        await visibleBounds(card)
        await page.mouse.move(1, 1)
        await card.waitFor({ state: "hidden" })
        return { pointerDismissal: true }
      } }
    }
    default:
      throw new Error(`Unexpected native-components reference: ${name}`)
  }
}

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

async function prepareNativeSurfaces(page, name, insideCanvas) {
  const check = (condition, reason) => {
    if (!condition) throw new Error(`${name}: ${reason}`)
  }
  const focus = (locator) => locator.evaluate((node) => node === document.activeElement && node.matches(":focus-visible"))
  const within = (box, surface) => box && surface && box.x >= surface.x && box.y >= surface.y
    && box.width > 0 && box.height > 0 && box.x + box.width <= surface.x + surface.width
    && box.y + box.height <= surface.y + surface.height
  const geometry = async (surface, contents) => {
    const bounds = await surface.boundingBox()
    check(insideCanvas(bounds), "expected the entire surface in the canvas")
    for (const item of contents) {
      await item.waitFor({ state: "visible" })
      check(within(await item.boundingBox(), bounds), `a content view extends outside the surface: ${item}`)
    }
    return bounds
  }

  if (name === "sheet-no-close-button-open") {
    const trigger = page.getByRole("button", { name: "Open Sheet", exact: true })
    const panel = page.getByRole("dialog", { name: "No Close Button", exact: true })
    const backdrop = page.locator('[data-slot="sheet-overlay"]')
    await trigger.waitFor({ state: "visible" })
    check(!await panel.isVisible() && !await backdrop.isVisible(), "the Sheet starts closed")
    await trigger.click()
    await page.locator('[data-slot="sheet-content"]:not([data-starting-style])').waitFor({ state: "visible" })
    await panel.evaluate(async (node) => Promise.all(node.getAnimations().map((animation) => animation.finished)))
    const title = panel.getByRole("heading", { name: "No Close Button", exact: true })
    const description = panel.getByText(
      "This sheet doesn't have a close button in the top-right corner. Click outside to close.", { exact: true },
    )
    const bounds = await geometry(panel, [title, description])
    const overlay = await backdrop.boundingBox()
    check(await panel.locator('[data-slot="sheet-close"]').count() === 0, "the no-close Sheet renders a close button")
    check(await panel.getAttribute("data-side") === "right" && insideCanvas(overlay)
      && overlay.x === 0 && overlay.y === 0 && overlay.width === viewport.width && overlay.height === viewport.height
      && bounds.x > overlay.x && bounds.x + bounds.width === overlay.width,
    "expected a full backdrop with exposed space to the left of the right Sheet")
    return { bounds, verification: { openedBy: "pointer", side: "right", backdrop: overlay, closeButtonPresent: false },
      afterCapture: async () => {
        await page.mouse.click((overlay.x + bounds.x) / 2, overlay.height / 2)
        await panel.waitFor({ state: "hidden" })
        await backdrop.waitFor({ state: "hidden" })
        await trigger.waitFor({ state: "visible" })
        return "backdrop-dismissed"
      } }
  }

  if (name === "scroll-area-keyboard-scrolled") {
    const area = page.locator('[data-slot="scroll-area"]')
    const port = area.locator('[data-slot="scroll-area-viewport"]')
    const first = port.getByText("v1.2.0-beta.50", { exact: true })
    const last = port.getByText("v1.2.0-beta.1", { exact: true })
    await area.locator('[data-slot="scroll-area-viewport"][tabindex="0"]').waitFor({ state: "visible" })
    await page.keyboard.press("Tab")
    check(await focus(port), "Tab did not visibly focus the real scroll viewport")
    const scroll = () => port.evaluate((node) => ({ top: node.scrollTop, max: node.scrollHeight - node.clientHeight }))
    const edge = async (end) => {
      await page.waitForFunction((bottom) => {
        const node = document.querySelector('[data-slot="scroll-area-viewport"]')
        if (!node || document.activeElement !== node || window.scrollY !== 0) return false
        const max = node.scrollHeight - node.clientHeight
        return max > node.clientHeight && Math.abs(node.scrollTop - (bottom ? max : 0)) <= 1
      }, end)
      const bounds = await geometry(port, [end ? last : first])
      check(!within(await (end ? first : last).boundingBox(), bounds), "the opposite tag also fits in the viewport")
      return scroll()
    }
    const initial = await edge(false)
    await page.keyboard.press("End")
    const end = await edge(true)
    const bounds = await geometry(area, [port])
    return { bounds, verification: { initial, end, focusedViewport: true, visibleTag: "v1.2.0-beta.1" },
      afterCapture: async () => {
        await page.keyboard.press("Home")
        return { key: "Home", ...(await edge(false)), visibleTag: "v1.2.0-beta.50" }
      } }
  }

  if (name === "menubar-keyboard-open") {
    const bar = page.getByRole("menubar")
    const file = bar.getByRole("menuitem", { name: "File", exact: true })
    const menu = page.getByRole("menu")
    await file.waitFor({ state: "visible" })
    await page.keyboard.press("Tab")
    check(await focus(file) && !await menu.isVisible(), "Tab should focus File while its menu stays closed")
    await page.keyboard.press("ArrowDown")
    await menu.waitFor({ state: "visible" })
    const items = [/^New Tab(?:\s|$)/, /^New Window(?:\s|$)/, /^New Incognito Window$/, /^Share$/, /^Print\.\.\.(?:\s|$)/]
      .map((label) => menu.getByRole("menuitem", { name: label }))
    await items[3].locator('svg.lucide-chevron-right').waitFor({ state: "visible" })
    const bounds = await geometry(menu, items)
    await geometry(bar, [file])
    check(await focus(items[0]) && await items[2].isDisabled(), "the first item should gain focus and Incognito stay disabled")
    return { bounds, verification: { openedBy: "Tab then ArrowDown", focusedItem: "New Tab", incognitoDisabled: true },
      afterCapture: async () => {
        await page.keyboard.press("Escape")
        await menu.waitFor({ state: "hidden" })
        check(await focus(file), "Escape did not restore File focus")
        await page.keyboard.press("ArrowDown")
        await items[4].click()
        await menu.waitFor({ state: "hidden" })
        return "escape-restored-file-focus-and-print-dismissed-menu"
      } }
  }

  if (name === "toast-visible") {
    const trigger = page.getByRole("button", { name: "Show Toast", exact: true })
    const card = page.locator('[data-slot="toast"]')
    const title = card.getByText("Event created", { exact: true })
    const description = card.getByText("Sunday, December 3 at 9:00 AM", { exact: true })
    const undo = card.getByRole("button", { name: "Undo", exact: true })
    // Base UI hides the collapsed toast's Close button from the accessibility tree until focused.
    const close = card.locator('button[data-slot="toast-close"][aria-label="Close toast"]')
    await trigger.waitFor({ state: "visible" })
    check(!await card.isVisible(), "the toast is visible before clicking Show Toast")
    const started = performance.now()
    await trigger.click()
    await page.mouse.move(0, 0)
    await page.locator('[data-slot="toast"]:not([data-starting-style])').waitFor({ state: "visible", timeout: 2000 })
    await card.evaluate(async (node) => Promise.all(node.getAnimations().map((animation) => animation.finished)))
    await close.locator("svg.lucide-x").waitFor({ state: "visible", timeout: 1500 })
    const bounds = await geometry(card, [title, description, undo, close])
    return { bounds, verification: {
      openedBy: "Show Toast click", title: await title.innerText(), undo: true,
      closeVisuallyPresent: true, closeAriaHidden: await close.getAttribute("aria-hidden") === "true",
    },
      afterCapture: async () => {
        await undo.click({ timeout: 1000 })
        await card.waitFor({ state: "hidden", timeout: 1500 })
        check(performance.now() - started < 3500, "Undo dismissal was too close to the default toast timeout")
        return "undo-dismissed"
      } }
  }
  throw new Error(`Unknown native surface reference: ${name}`)
}

async function prepareNativeDetails(page, name, theme, insideCanvas) {
  const root = page.locator("#root")
  const slot = (name) => root.locator(`[data-slot="${name}"]`)
  const text = (value) => root.getByText(value, { exact: true })
  const horizontalSeparator = root.locator('[data-slot="separator"][data-orientation="horizontal"][aria-orientation="horizontal"]')
  const requirements = {
    "alert-destructive": [
      root.getByRole("alert").and(root.locator(".cn-alert-variant-destructive")),
      text("Payment failed"),
      text("Your payment could not be processed. Please check your payment method and try again."),
      root.locator('[data-slot="alert"] svg.lucide-circle-alert'),
    ],
    "badge-variants": ["Default", "Secondary", "Destructive", "Outline", "Ghost"].map((label) =>
      slot("badge").and(root.locator(`[data-variant="${label.toLowerCase()}"]`)).and(text(label))),
    "breadcrumb-basic": [
      slot("breadcrumb"), root.getByRole("link", { name: "Home", exact: true }),
      root.getByRole("link", { name: "Components", exact: true }),
      root.locator('[data-slot="breadcrumb-page"][aria-current="page"]').and(text("Breadcrumb")),
      slot("breadcrumb-separator").nth(0).locator("svg.lucide-chevron-right"),
      slot("breadcrumb-separator").nth(1).locator("svg.lucide-chevron-right"),
    ],
    "card-small": [
      root.locator('[data-slot="card"][data-size="sm"]'), text("Scheduled reports"),
      text("Weekly snapshots. No more manual exports."),
      text("Choose a schedule (daily, or weekly)."), text("Send to channels or specific teammates."),
      text("Include charts, tables, and key metrics."),
      root.getByRole("button", { name: "Set up scheduled reports", exact: true }),
      root.getByRole("button", { name: "See what's new", exact: true }),
      ...[0, 1, 2].map((index) => slot("card-content").locator("svg.lucide-chevron-right").nth(index)),
    ],
    "kbd-demo": [
      ...["⌘", "⇧", "⌥", "⌃"].map((key) => slot("kbd-group").nth(0).locator('kbd[data-slot="kbd"]').and(text(key))),
      ...["Ctrl", "B"].map((key) => slot("kbd-group").nth(1).locator('kbd[data-slot="kbd"]').and(text(key))),
      slot("kbd-group").nth(1).getByText("+", { exact: true }),
    ],
    "separator-demo": [
      text("shadcn/ui"), text("The Foundation for your Design System"),
      horizontalSeparator,
      text("A set of beautifully designed components that you can customize, extend, and build on."),
    ],
  }
  await page.mouse.move(0, 0)
  const measure = async () => {
    const bounds = {}
    for (const [index, locator] of requirements[name].entries()) {
      await locator.waitFor({ state: "visible" })
      const box = await locator.boundingBox()
      const rendered = await locator.evaluate((node) => node.checkVisibility({
        checkOpacity: true, checkVisibilityCSS: true, contentVisibilityAuto: true,
      }))
      if (!rendered || !insideCanvas(box)) {
        throw new Error(`Expected ${name} target ${index + 1} inside the full canvas: ${JSON.stringify(box)}`)
      }
      if (locator === horizontalSeparator && box.height !== 1) {
        throw new Error(`Expected the rendered horizontal Separator to be 1 CSS px: ${JSON.stringify(box)}`)
      }
      bounds[`target${index + 1}`] = box
    }
    const pageState = await page.evaluate(() => ({
      classTheme: document.documentElement.classList.contains("dark") ? "dark" : "light",
      colorScheme: matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light",
      neutralFocus: document.activeElement === document.body,
      scrollX, scrollY,
    }))
    if (pageState.classTheme !== theme || pageState.colorScheme !== theme || !pageState.neutralFocus
        || pageState.scrollX !== 0 || pageState.scrollY !== 0) {
      throw new Error(`Expected neutral ${theme} state for ${name}: ${JSON.stringify(pageState)}`)
    }
    return { bounds, pageState }
  }
  const { bounds, pageState } = await measure()
  return {
    bounds,
    verification: { ...pageState, visibleTargets: Object.keys(bounds).length },
    afterCapture: async () => {
      const after = await measure()
      if (JSON.stringify(after.bounds) !== JSON.stringify(bounds)) {
        throw new Error(`Reference geometry changed during capture: ${name}`)
      }
      return "initial-state-retained"
    },
  }
}

async function prepareNativeContent(page, name, theme, insideCanvas) {
  const root = page.locator("#root")
  const slot = (name) => root.locator(`[data-slot="${name}"]`)
  const text = (name) => root.getByText(name, { exact: true })
  const button = (name) => root.getByRole("button", { name, exact: true })
  const link = (name) => root.getByRole("link", { name, exact: true })
  const terms = "Accept terms and conditions"
  const select = root.locator('select[data-slot="native-select"]')
  const pages = root.locator('nav a[href="#"]')
  const skeleton = slot("skeleton")
  const requirements = {
    "button-group-compact": [button("Archive"), button("Report"), button("Snooze"),
      button("More Options").and(root.locator('[aria-expanded="false"]')),
      button("More Options").locator("svg.lucide-ellipsis")],
    "item-outline-initial": [slot("item").nth(0), text("Basic Item"), text("A simple item with title and description."),
      button("Action"), link("Your profile has been verified."),
      slot("item").nth(1).locator("svg.lucide-badge-check"), slot("item").nth(1).locator("svg.lucide-chevron-right")],
    "label-terms-unchecked": [root.getByRole("checkbox", { name: terms, exact: true, checked: false }),
      root.locator('label[for="terms"]').and(text(terms))],
    "native-select-status-placeholder": [select, root.locator('[data-slot="native-select-icon"].lucide-chevron-down')],
    "pagination-page-two": [
      pages.and(root.locator('[aria-label="Go to previous page"]')).locator("svg.lucide-chevron-left"),
      pages.and(text("1")), pages.and(root.locator('[aria-current="page"]')).and(text("2")),
      pages.and(text("3")), slot("pagination-ellipsis").locator("svg.lucide-ellipsis"),
      pages.and(root.locator('[aria-label="Go to next page"]')).locator("svg.lucide-chevron-right")],
    "skeleton-person-static": [0, 1, 2].map((i) => skeleton.nth(i)),
  }
  await page.mouse.move(0, 0)
  const measure = async () => {
    const bounds = {}
    for (const [index, locator] of requirements[name].entries()) {
      await locator.waitFor({ state: "visible" })
      const box = await locator.boundingBox()
      const rendered = await locator.evaluate((node) => node.checkVisibility({
        checkOpacity: true, checkVisibilityCSS: true, contentVisibilityAuto: true,
      }))
      if (!rendered || !insideCanvas(box)) throw new Error(`Incomplete ${name} target ${index + 1}`)
      bounds[`target${index + 1}`] = box
    }
    const pageState = await page.evaluate(() => ({
      theme: document.documentElement.classList.contains("dark") ? "dark" : "light",
      neutralFocus: document.activeElement === document.body,
      reducedMotion: matchMedia("(prefers-reduced-motion: reduce)").matches,
      scrollX, scrollY,
    }))
    if (pageState.theme !== theme || !pageState.neutralFocus || !pageState.reducedMotion
        || pageState.scrollX !== 0 || pageState.scrollY !== 0) {
      throw new Error(`Expected the neutral initial ${theme} state for ${name}`)
    }
    let state
    if (name === "button-group-compact") {
      if (await button("Go Back").isVisible() || await page.getByRole("menu").isVisible()) {
        throw new Error("Expected the compact Button Group with its menu closed")
      }
      state = "compact-menu-closed"
    } else if (name === "item-outline-initial") {
      if (await root.locator('[data-slot="item"][data-variant="outline"]').count() !== 2
          || await slot("item").nth(1).getAttribute("data-size") !== "sm") {
        throw new Error("Expected the normal and small outline Items")
      }
      state = "outline-and-small-linked-outline"
    } else if (name === "label-terms-unchecked") {
      state = "terms-label-bound-and-unchecked"
    } else if (name === "native-select-status-placeholder") {
      const selection = await select.evaluate((node) => ({
        value: node.value,
        open: node.matches(":open"),
        disabled: node.disabled,
        options: [...node.options].map((option) => option.text),
      }))
      if (selection.value !== "" || selection.open || selection.disabled
          || JSON.stringify(selection.options) !== JSON.stringify(["Select status", "Todo", "In Progress", "Done", "Cancelled"])) {
        throw new Error(`Unexpected Native Select state: ${JSON.stringify(selection)}`)
      }
      state = selection
    } else if (name === "pagination-page-two") {
      if (await text("Previous").isVisible() || await text("Next").isVisible()) {
        throw new Error("Expected the compact Pagination step controls")
      }
      state = "compact-current-page-two"
    } else {
      const dimensions = [[48, 48], [250, 16], [200, 16]]
      if (await skeleton.count() !== 3 || dimensions.some(([width, height], index) =>
        bounds[`target${index + 1}`].width !== width || bounds[`target${index + 1}`].height !== height)) {
        throw new Error("Expected all three original Skeleton placeholders")
      }
      const avatarRadius = await skeleton.first().evaluate((node) => getComputedStyle(node).borderTopLeftRadius)
      if (!avatarRadius.endsWith("px") || Number.parseFloat(avatarRadius) < 24) {
        throw new Error(`Expected the generated Nova Skeleton to preserve the circular demo shape: ${avatarRadius}`)
      }
      state = {
        capture: "static-screenshot-with-infinite-animations-disabled",
        avatarRadius, generatedModuleSha256: generatedSkeletonSha,
      }
    }
    return { bounds, verification: { ...pageState, state } }
  }
  const { bounds, verification } = await measure()
  return {
    bounds, verification,
    afterCapture: async () => {
      const after = await measure()
      if (JSON.stringify(after) !== JSON.stringify({ bounds, verification })) {
        throw new Error(`Reference state or layout changed during capture: ${name}`)
      }
      return "initial-state-retained"
    },
  }
}

async function prepareNativeLayout(page, name, theme, insideCanvas) {
  const root = page.locator("#root")
  const slot = (name) => root.locator(`[data-slot="${name}"]`)
  const bodyRows = slot("table-body").getByRole("row")
  const text = (value) => root.getByText(value, { exact: true })
  const image = root.getByRole("img", { name: "Photo", exact: true })
  const spinner = root.getByRole("status", { name: "Loading", exact: true })
  const heading = root.getByRole("heading", { name: "The People of the Kingdom", level: 2 })
  const table = slot("table-container")
  const targets = {
    "aspect-ratio-landscape": [slot("aspect-ratio"), image],
    "empty-projects": [slot("empty"), slot("empty-icon").locator("svg.tabler-icon-folder-code"),
      text("No Projects Yet"),
      text("You haven't created any projects yet. Get started by creating your first project."),
      root.getByRole("button", { name: "Create Project", exact: true }),
      root.getByRole("button", { name: "Import Project", exact: true }),
      root.locator('a[href="#"]').and(text("Learn More")).locator("svg.lucide-arrow-up-right")],
    "spinner-payment-reduced": [slot("item"), slot("item-media"), text("Processing payment..."), text("$100.00")],
    "table-footer-initial": [table, root.locator("caption").and(text("A list of your recent invoices.")),
      ...["Invoice", "Status", "Method", "Amount"].map((label) =>
        root.getByRole("columnheader", { name: label, exact: true })),
      ...["INV001", "INV002", "INV003"].map(text), text("Total"), text("$2,500.00")],
    "typography-heading-two": [heading],
  }
  await page.mouse.move(0, 0)
  if (name === "aspect-ratio-landscape") await image.evaluate((node) => node.decode())

  const measure = async () => {
    const bounds = {}
    for (const [index, target] of targets[name].entries()) {
      await target.waitFor({ state: "visible" })
      const box = await target.boundingBox()
      if (!insideCanvas(box)) throw new Error(`Incomplete ${name} target ${index + 1}: ${JSON.stringify(box)}`)
      bounds[`target${index + 1}`] = box
    }
    const pageState = await page.evaluate(() => ({
      theme: document.documentElement.classList.contains("dark") ? "dark" : "light",
      neutralFocus: document.activeElement === document.body,
      reducedMotion: matchMedia("(prefers-reduced-motion: reduce)").matches,
      scrollX, scrollY,
    }))
    if (pageState.theme !== theme || !pageState.neutralFocus || !pageState.reducedMotion
        || pageState.scrollX !== 0 || pageState.scrollY !== 0) {
      throw new Error(`Expected the neutral ${theme} layout state for ${name}`)
    }
    let state
    if (name === "aspect-ratio-landscape") {
      const frame = bounds.target1
      state = await image.evaluate((node) => ({
        naturalWidth: node.naturalWidth, naturalHeight: node.naturalHeight,
        objectFit: getComputedStyle(node).objectFit, filter: getComputedStyle(node).filter,
      }))
      if (Math.abs(frame.height - frame.width * 9 / 16) > 0.5
          || JSON.stringify(frame) !== JSON.stringify(bounds.target2)
          || state.naturalWidth !== 120 || state.naturalHeight !== 120 || state.objectFit !== "cover"
          || !state.filter.includes("grayscale(1)") || state.filter.includes("brightness(0.2)") !== (theme === "dark")) {
        throw new Error(`Unexpected Aspect Ratio photo geometry or style: ${JSON.stringify(state)}`)
      }
    } else if (name === "empty-projects") {
      if (!(await targets[name][4].isEnabled() && await targets[name][5].isEnabled())) {
        throw new Error("Expected both Empty project actions enabled")
      }
      state = "empty-with-create-import-and-learn-more"
    } else if (name === "spinner-payment-reduced") {
      await spinner.waitFor({ state: "visible" })
      // Rotation changes the visual bounding box between frames, even though
      // the layout box and the screenshot's initial rotation are fixed.
      const animation = await spinner.evaluate((node) => {
        const css = getComputedStyle(node)
        return { name: css.animationName, count: css.animationIterationCount, width: css.width, height: css.height }
      })
      if (animation.width !== "16px" || animation.height !== "16px"
          || animation.name !== "spin" || animation.count !== "infinite") {
        throw new Error(`Expected the upstream 16px Loader2 spin: ${JSON.stringify(animation)}`)
      }
      state = { upstreamStillSpinsUnderReducedMotion: true, screenshotAnimation: "disabled-at-start" }
    } else if (name === "table-footer-initial") {
      state = await table.evaluate((node) => ({
        width: node.clientWidth, contentWidth: node.scrollWidth, scrollLeft: node.scrollLeft,
        horizontalOverflow: getComputedStyle(node).overflowX,
      }))
      if (await bodyRows.count() !== 3 || await slot("table-footer").getByRole("cell").count() !== 2
          || await slot("table-footer").getByRole("cell").first().getAttribute("colspan") !== "3"
          || state.scrollLeft !== 0 || state.horizontalOverflow !== "auto") {
        throw new Error(`Unexpected Table footer or initial scroll state: ${JSON.stringify(state)}`)
      }
    } else {
      const border = await heading.evaluate((node) => getComputedStyle(node).borderBottomWidth)
      if (border !== "1px") throw new Error("Expected the pinned H2 bottom border")
      state = "h2-with-bottom-border"
    }
    return { bounds, verification: { ...pageState, state } }
  }
  const first = await measure()
  return {
    ...first,
    afterCapture: async () => {
      if (JSON.stringify(await measure()) !== JSON.stringify(first)) {
        throw new Error(`Reference state or layout changed during capture: ${name}`)
      }
      return "capture-state-retained"
    },
  }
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
              #canvas{box-sizing:border-box;width:100vw;height:100vh;padding:16px;display:grid;place-items:${fixture.top ? "start center" : "center"}}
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
          if (nativeP5 || nativeComponents || nativeSurfaces || nativeSearch || nativeDetails || nativeContent || nativeLayout) {
            page.setDefaultTimeout(10_000)
            const font = await page.evaluate(async () => {
              const faces = await document.fonts.load("14px Geist")
              await document.fonts.ready
              return faces.length
            })
            if (!font) throw new Error("The pinned Geist font did not load")
            const prepare = nativeSurfaces ? prepareNativeSurfaces
              : nativeSearch ? prepareNativeSearch : nativeComponents ? prepareNativeComponents : prepareNativeP5
            const { bounds, verification, afterCapture } = nativeLayout
              ? await prepareNativeLayout(page, name, theme, insideCanvas)
              : nativeContent
              ? await prepareNativeContent(page, name, theme, insideCanvas)
              : nativeDetails ? await prepareNativeDetails(page, name, theme, insideCanvas)
              : await prepare(page, name, insideCanvas)
            const wrapper = await page.locator("#root").boundingBox()
            if (!insideCanvas(wrapper) || wrapper.width !== fixture.width
                || Math.abs(wrapper.x + wrapper.width / 2 - viewport.width / 2) > 0.5
                || (fixture.top ? Math.abs(wrapper.y - 16) > 0.5
                  : Math.abs(wrapper.y + wrapper.height / 2 - viewport.height / 2) > 0.5)) {
              throw new Error(`Expected complete ${name} fixture: ${JSON.stringify(wrapper)}`)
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
      const repeatImage = repeatMatches && !verifiedRepeats ? image : `${name}-${theme}-repeat.png`
      if (repeatImage !== image) await writeFile(join(destination, repeatImage), repeat.bytes)
      captures.push({ case: name, theme, variant: fixture.variant, state: fixture.state,
        example: `https://github.com/shadcn-ui/ui/blob/${revision}/apps/v4/examples/base/${fixture.example}.tsx`,
        image, sha256: first.sha256, repeatImage, repeatSha256: repeat.sha256, repeatMatches,
        bounds: first.bounds, wrapper: first.wrapper, repeatBounds: repeat.bounds, repeatWrapper: repeat.wrapper,
        ...(verifiedRepeats && { verification: [first.verification, repeat.verification] }) })
    }
  }
  const lock = await readFile(join(work, "package-lock.json"))
  if (nativeLayout && hash(lock) !== layoutLockHash) throw new Error("Layout fixture lockfile changed during installation")
  if (nativeSearch && hash(lock) !== searchLockHash) throw new Error("Input OTP fixture lockfile changed during installation")
  await writeFile(join(destination, "package-lock.json"), lock)
  await writeFile(join(destination, "provenance.json"), JSON.stringify({
    ...(verifiedRepeats && { schemaVersion: 1, fixtureGroup: selection.slice(2) }),
    sourceRevision: revision, sourceSha256, browser: browser.version(), node: process.version,
    style: "base-nova", iconLibrary: "lucide", viewport, deviceScaleFactor: 1, locale: "en-US",
    reducedMotion: "reduce", comparison: "upstream visual reference",
    dependencies: installedDependencies, packageLockSha256: hash(lock), fontSha256: hash(geist),
    ...((nativeSearch || nativeLayout) && { basePackageLockSha256: publishedLockHash }),
    ...(nativeLayout && { generatedModuleSha256: layoutModuleHashes, transformationPatchSha256: layoutPatchHash,
      photo: { source: "https://avatar.vercel.sh/shadcn1", sha256: layoutPhotoHash } }),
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
  if (nativeSearch) {
    const upstreamLock = await readFile(join(work, "upstream-pnpm-lock.yaml"), "utf8")
    const receipt = upstreamLock.match(/^  input-otp@1[.]4[.]2:\n    resolution: \{integrity: ([^}]+)\}/m)
    if (receipt?.[1] !== otpIntegrity) throw new Error("Input OTP does not match the pinned upstream package integrity")
  }
  if (nativeLayout) {
    const upstreamLock = await readFile(join(work, "upstream-pnpm-lock.yaml"), "utf8")
    for (const [name, integrity] of Object.entries(tabler)) {
      if (!upstreamLock.includes(`  '${name}@${tablerVersion}':\n    resolution: {integrity: ${integrity}}`)) {
        throw new Error(`Tabler package ${name} differs from the pinned upstream lock`)
      }
    }
    // Materialize the layout demos' authored modules with the exact Base Nova
    // class changes emitted by the pinned createStyleMap and transformStyle.
    const patch = new URL("./shadcn-base-nova-layout.patch", import.meta.url)
    if (hash(await readFile(patch)) !== layoutPatchHash) throw new Error("Unexpected Base Nova layout patch")
    run("git", ["apply", "--unidiff-zero", fileURLToPath(patch)])
    for (const [name, digest] of Object.entries(layoutModuleHashes)) {
      if (hash(await readFile(join(work, `ui/${name}.tsx`))) !== digest) {
        throw new Error(`Generated Base Nova ${name} bytes changed`)
      }
    }
    // The Next image wrapper supplies fill geometry. Keep the original demo
    // styles and embed the tracked bytes, verified against the upstream URL.
    const photo = await readFile(new URL("../../apps/docs/assets/aspect-ratio.png", import.meta.url))
    if (hash(photo) !== layoutPhotoHash) throw new Error("Unexpected pinned Aspect Ratio photo")
    await writeFile(join(work, "next-image.tsx"), `
      export default function Image({ src, fill, ...props }) {
        if (!fill || src !== "https://avatar.vercel.sh/shadcn1") throw new Error("Unexpected upstream photo")
        return <img {...props} src="data:image/png;base64,${photo.toString("base64")}"
          style={{ position: "absolute", inset: 0, width: "100%", height: "100%" }} />
      }
    `)
  }
  const config = await readFile(join(work, "registry-config.ts"), "utf8")
  const nova = config.match(/name: "base-nova",[^}]+\}/)?.[0]
  if (!["base: \"base\"", "style: \"nova\"", "iconLibrary: \"lucide\"", "font: \"geist\""]
    .every((setting) => nova?.includes(setting))) {
    throw new Error("The pinned Base Nova preset did not supply the expected Lucide and Geist configuration")
  }

  if (nativeContent) {
    // The pinned page imports generated styles/base-nova/ui, whose
    // build-registry.mts applies createStyleMap and transformStyle. For
    // Skeleton the output is exactly this one cn() class substitution.
    // The generated byte hash was checked with those pinned upstream transforms.
    const file = join(work, "ui/skeleton.tsx")
    const original = await readFile(file, "utf8")
    const novaStyles = await readFile(join(work, "style-nova.css"), "utf8")
    const styles = [...novaStyles.matchAll(/^\s*\.cn-skeleton\s*\{\s*@apply ([^;]+);\s*\}\s*$/gm)]
    if (styles.length !== 1) throw new Error("Missing unique pinned Nova Skeleton style")
    const generated = original.replace('cn("cn-skeleton animate-pulse", className)',
      `cn("${styles[0][1]} animate-pulse", className)`)
    if (hash(generated) !== generatedSkeletonSha) throw new Error("Generated Base Nova Skeleton bytes changed")
    await writeFile(file, generated)
  }

  await writeFile(join(work, "package.json"), JSON.stringify({ name: "nsh-shadcn-dropdown-reference", private: true, dependencies: installedDependencies }))
  if (lockBytes) await writeFile(join(work, "package-lock.json"), lockBytes)
  run("npm", [publishedLock ? "ci" : "install", "--cache", join(work, "npm-cache"), "--no-audit", "--no-fund"])

  const globals = await readFile(join(work, "globals.css"), "utf8")
  if (!globals.includes('@import "shadcn/tailwind.css";')) throw new Error("Unexpected pinned Tailwind import")
  await writeFile(join(work, "globals.css"), globals.replace(
    '@import "shadcn/tailwind.css";', '@import "./shadcn.css";\n@import "./style-nova.css";',
  ))
  await writeFile(join(work, "main.tsx"), `
    import { createRoot } from "react-dom/client"
    ${nativeSurfaces ? 'import { Toaster } from "./ui/toast"' : ""}
    ${[...new Set(Object.values(formCases).map(({ demo, example, defaultExport }) =>
      `import ${defaultExport ? demo : `{ ${demo} }`} from "./${example}"`,
    ))].join("\n")}
    const fixtures = { ${Object.entries(formCases).map(([name, { demo }]) => `"${name}": ${demo}`).join(", ")} }
    const Component = fixtures[document.body.dataset.fixture]
    createRoot(document.getElementById("root")!).render(${
      nativeSurfaces ? '<><Component />{document.body.dataset.fixture === "toast-visible" && <Toaster />}</>' : "<Component />"
    })
  `)
  // Keep the upstream selector. The standalone wrapper fixes the same preset
  // without Next.js routing and uses the actual version-pinned Lucide SVGs.
  await writeFile(join(work, "icon-config.ts"), 'export function useDesignSystemSearchParams() { return [{ iconLibrary: "lucide" }] }\n')
  const icons = ["CheckIcon", "ChevronRightIcon", "ChevronDownIcon", "ChevronUpIcon"]
  if (nativeSurfaces) icons.push("XIcon", "CircleCheckIcon", "InfoIcon", "TriangleAlertIcon", "OctagonXIcon", "Loader2Icon")
  if (nativeSearch) icons.push("MinusIcon", "XIcon")
  if (nativeContent) icons.push("ChevronLeftIcon", "MoreHorizontalIcon")
  if (nativeLayout) icons.push("Loader2Icon")
  await writeFile(join(work, "icon-lucide.tsx"), `
    import { ${icons.join(", ")} } from "lucide-react"
    const icons = { ${icons.join(", ")} }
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
    ...(nativeLayout ? ["--alias:next/image=./next-image.tsx"] : []),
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
