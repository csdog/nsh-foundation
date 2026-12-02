#!/usr/bin/env node
import { execFileSync } from "node:child_process"
import { createHash } from "node:crypto"
import { mkdir, mkdtemp, readFile, rm, writeFile } from "node:fs/promises"
import { tmpdir } from "node:os"
import { dirname, join, resolve } from "node:path"
import { pathToFileURL } from "node:url"

const [output, fixturePath, option] = process.argv.slice(2)
const forms = fixturePath === "--forms" || option === "--forms"
if (output === "--help") {
  console.log("Usage: node scripts/ui-baseline/capture_shadcn_dropdown_menu.mjs OUTPUT [VISUAL_FIXTURES_JSON] [--forms]")
  console.log("Install Chromium with playwright-core 1.62.0 first, or set PLAYWRIGHT_EXECUTABLE_PATH.")
  console.log("Set NSH_SHADCN_LOCKFILE to reuse the package-lock.json from a previous capture.")
  process.exit(0)
}
if (!output || process.argv.length > 5 || (option && option !== "--forms") || (fixturePath === "--forms" && option)) {
  throw new Error("Pass an output directory, an optional fixture configuration, and optionally --forms")
}

const fixtureKey = "dropdown-menu-default-open"
const fixtureFile = !fixturePath || fixturePath === "--forms"
  ? new URL("./visual-fixtures.json", import.meta.url) : fixturePath
const formCases = {
  "checkbox-focused": { demo: "CheckboxBasic", example: "checkbox-basic", width: 224, variant: "basic", state: "keyboard-focused" },
  "input-disabled": { demo: "InputDisabled", example: "input-disabled", width: 320, variant: "disabled", state: "initial" },
  "select-focused": { demo: "SelectDemo", example: "select-demo", width: 192, variant: "default", state: "keyboard-focused" },
}
const uiSource = (name) => `apps/v4/registry/bases/base/ui/${name}.tsx`
const fixtureBytes = await readFile(fixtureFile)
const { canvas: viewport, themes, shadcn } = JSON.parse(fixtureBytes)[fixtureKey]
if (shadcn.revision !== "0e5b2e621a9ee4cf6a604bbe6c5c0d5b70561eb4"
    || shadcn.path !== "/examples/base/dropdown-menu-demo"
    || viewport.width !== 384 || viewport.height !== 480 || themes.join(",") !== "light,dark") {
  throw new Error("Unexpected pinned Base Nova Dropdown Menu fixture")
}

const destination = resolve(output, "shadcn", forms ? "forms" : "dropdown-menu")
const origin = `https://raw.githubusercontent.com/shadcn-ui/ui/${shadcn.revision}`
const sources = {
  ...(forms ? {
    ...Object.fromEntries(Object.values(formCases).map(({ example }) => [
      `${example}.tsx`, `apps/v4/examples/base/${example}.tsx`,
    ])),
    ...Object.fromEntries(["checkbox", "field", "input", "label", "select", "separator"].map((name) => [
      `ui/${name}.tsx`, uiSource(name),
    ])),
  } : {
    "demo.tsx": "apps/v4/examples/base/dropdown-menu-demo.tsx",
    "ui/button.tsx": uiSource("button"),
    "ui/dropdown-menu.tsx": uiSource("dropdown-menu"),
  }),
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
const work = await mkdtemp(join(tmpdir(), "nsh-shadcn-dropdown-"))
const run = (command, args) => execFileSync(command, args, { cwd: work, stdio: "inherit", timeout: 120_000 })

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
              #root{width:100%;max-width:${fixture.width}px}
            </style></head><body data-fixture="${name}"><div id="canvas"><main id="root"></main></div></body></html>`)
          await page.addStyleTag({ content: css })
          await page.addScriptTag({ content: script })

          const control = name === "checkbox-focused" ? page.getByRole("checkbox", { name: "Accept terms and conditions", exact: true })
            : name === "input-disabled" ? page.getByRole("textbox", { name: "Email", exact: true })
            : page.locator('[data-slot="select-trigger"][role="combobox"]')
          await control.waitFor({ state: "visible" })
          if (name === "select-focused") {
            await control.locator("svg.lucide-chevron-down").waitFor({ state: "visible" })
          }
          const bounds = await control.boundingBox()
          const wrapper = await page.locator("#root").boundingBox()
          const insideCanvas = (box) => box && box.x >= 0 && box.y >= 0 && box.width > 0 && box.height > 0
            && box.x + box.width <= viewport.width && box.y + box.height <= viewport.height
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
          if ((await control.evaluate(checkFocus)).active) throw new Error("Fixture stole focus before Tab")
          if (name === "input-disabled") {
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
          const bytes = await page.screenshot({ animations: "disabled", caret: "hide", scale: "css" })
          if (bytes.readUInt32BE(16) !== viewport.width || bytes.readUInt32BE(20) !== viewport.height) {
            throw new Error(`Unexpected PNG dimensions for ${name}`)
          }
          attempts.push({ bytes, bounds, wrapper, sha256: hash(bytes) })

          if (name === "checkbox-focused") {
            await page.keyboard.press("Space")
            if (await control.getAttribute("aria-checked") !== "true") throw new Error("Space did not activate the focused checkbox")
          } else if (name === "select-focused") {
            await page.keyboard.press("ArrowDown")
            await page.getByRole("option", { name: "Banana", exact: true }).waitFor({ state: "visible" })
          }
        } finally {
          await page.close()
        }
      }
      const [first, repeat] = attempts
      const image = `${name}-${theme}.png`
      await writeFile(join(destination, image), first.bytes)
      const repeatMatches = first.bytes.equals(repeat.bytes)
      const repeatImage = repeatMatches ? image : `${name}-${theme}-repeat.png`
      if (!repeatMatches) await writeFile(join(destination, repeatImage), repeat.bytes)
      captures.push({ case: name, theme, variant: fixture.variant, state: fixture.state,
        example: `https://github.com/shadcn-ui/ui/blob/${shadcn.revision}/apps/v4/examples/base/${fixture.example}.tsx`,
        image, sha256: first.sha256, repeatImage, repeatSha256: repeat.sha256, repeatMatches,
        bounds: first.bounds, wrapper: first.wrapper, repeatBounds: repeat.bounds, repeatWrapper: repeat.wrapper })
    }
  }
  const lock = await readFile(join(work, "package-lock.json"))
  await writeFile(join(destination, "package-lock.json"), lock)
  await writeFile(join(destination, "provenance.json"), JSON.stringify({
    sourceRevision: shadcn.revision, sourceSha256, browser: browser.version(), node: process.version,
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
  const publishedLock = process.env.NSH_SHADCN_LOCKFILE
  if (publishedLock) await writeFile(join(work, "package-lock.json"), await readFile(publishedLock))
  run("npm", [publishedLock ? "ci" : "install", "--cache", join(work, "npm-cache"), "--no-audit", "--no-fund"])

  const globals = await readFile(join(work, "globals.css"), "utf8")
  if (!globals.includes('@import "shadcn/tailwind.css";')) throw new Error("Unexpected pinned Tailwind import")
  await writeFile(join(work, "globals.css"), globals.replace(
    '@import "shadcn/tailwind.css";', '@import "./shadcn.css";\n@import "./style-nova.css";',
  ))
  await writeFile(join(work, "main.tsx"), forms ? `
    import { createRoot } from "react-dom/client"
    ${Object.values(formCases).map(({ demo, example }) => `import { ${demo} } from "./${example}"`).join("\n")}
    const fixtures = { ${Object.entries(formCases).map(([name, { demo }]) => `"${name}": ${demo}`).join(", ")} }
    const Component = fixtures[document.body.dataset.fixture]
    createRoot(document.getElementById("root")!).render(<Component />)
  ` : `
    import { createRoot } from "react-dom/client"
    import { DropdownMenuDemo } from "./demo"
    createRoot(document.getElementById("root")!).render(<DropdownMenuDemo />)
  `)
  // Keep the upstream selector. The standalone wrapper fixes the same preset
  // without Next.js routing and uses the actual version-pinned Lucide SVGs.
  await writeFile(join(work, "icon-config.ts"), 'export function useDesignSystemSearchParams() { return [{ iconLibrary: "lucide" }] }\n')
  await writeFile(join(work, "icon-lucide.tsx"), `
    import { CheckIcon, ChevronRightIcon${forms ? ", ChevronDownIcon, ChevronUpIcon" : ""} } from "lucide-react"
    const icons = { CheckIcon, ChevronRightIcon${forms ? ", ChevronDownIcon, ChevronUpIcon" : ""} }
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
    ...(forms ? ["--alias:@/registry/bases/base/ui=./ui"] : []),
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
  const measurements = {}
  const images = {}
  async function captureDropdown() {
    for (const theme of themes) {
      const page = await browser.newPage({ viewport, deviceScaleFactor: 1, locale: "en-US", colorScheme: theme, reducedMotion: "reduce" })
      const html = `<!doctype html><html class="style-nova${theme === "dark" ? " dark" : ""}" lang="en"><head><meta charset="utf-8">
      <style>
        @font-face{font-family:Geist;src:url(data:font/woff2;base64,${geist.toString("base64")}) format("woff2");font-weight:100 900}
        body{--font-sans:Geist,sans-serif;--font-heading:Geist,sans-serif;font-family:var(--font-sans);background:var(--background);color:var(--foreground)}
        #root{margin:24px;display:flex;align-items:flex-start;justify-content:flex-start}
      </style></head><body><main id="root"></main></body></html>`
      await page.setContent(html)
      await page.addStyleTag({ content: css })
      await page.addScriptTag({ content: script })
      const trigger = page.getByRole("button", { name: "Open", exact: true })
      const menu = page.getByRole("menu", { exact: true })
      await trigger.waitFor({ state: "visible" })
      await menu.waitFor({ state: "hidden" })
      const fonts = await page.evaluate(async () => {
        const faces = await document.fonts.load("14px Geist")
        await document.fonts.ready
        return faces.length
      })
      if (!fonts) throw new Error("The pinned Geist font did not load")
      const anchor = await trigger.boundingBox()
      if (!anchor || anchor.x !== 24 || anchor.y !== 24) throw new Error(`Unexpected ${theme} trigger position`)
      images[`dropdown-menu-default-initial-${theme}.png`] = await page.screenshot({ animations: "disabled", caret: "hide" })

      await trigger.click()
      await menu.waitFor({ state: "visible" })
      await menu.getByText("My Account", { exact: true }).waitFor({ state: "visible" })
      for (const name of ["Profile", "Billing", "Settings", "Team", "Invite users", "New Team", "GitHub", "Support", "API", "Log out"]) {
        await menu.getByRole("menuitem", { name: new RegExp(`^${name}(?:\\s|$)`) }).waitFor({ state: "visible" })
      }
      if (!await menu.getByRole("menuitem", { name: "API", exact: true }).isDisabled()) throw new Error("Expected the upstream API item to be disabled")
      await menu.locator('[data-slot="dropdown-menu-sub-trigger"] svg.lucide-chevron-right').waitFor({ state: "visible" })
      await page.mouse.move(viewport.width - 1, viewport.height - 1)
      images[`dropdown-menu-default-open-${theme}.png`] = await page.screenshot({ animations: "disabled", caret: "hide" })
      const panel = await menu.boundingBox()
      const menuFits = await menu.evaluate((element) => element.scrollHeight <= element.clientHeight + 1)
      if (!panel || panel.x < 0 || panel.y < anchor.y + anchor.height
          || panel.x + panel.width > viewport.width || panel.y + panel.height > viewport.height || !menuFits) {
        throw new Error(`Expected the complete ${theme} menu below its trigger and inside the shared canvas`)
      }
      measurements[theme] = { trigger: anchor, openPanel: panel }
      await page.close()
    }
    for (const [name, bytes] of Object.entries(images)) {
      if (bytes.readUInt32BE(16) !== viewport.width || bytes.readUInt32BE(20) !== viewport.height) {
        throw new Error(`Unexpected PNG dimensions for ${name}`)
      }
      await writeFile(join(destination, name), bytes)
    }
    const lock = await readFile(join(work, "package-lock.json"))
    await writeFile(join(destination, "package-lock.json"), lock)
    await writeFile(join(destination, "provenance.json"), JSON.stringify({
      fixture: fixtureKey, fixtureSha256: hash(fixtureBytes), sourceRevision: shadcn.revision,
      example: `https://github.com/shadcn-ui/ui/blob/${shadcn.revision}/${sources["demo.tsx"]}`,
      sourceSha256, capture: "Pinned upstream Base Nova example in a standalone React wrapper",
      iconLibrary: "lucide", iconRendering: "Pinned upstream selector with the Base Nova preset and Lucide SVG imports",
      dependencies, packageLockSha256: hash(lock), fontSha256: hash(geist),
      runnerSha256: hash(await readFile(new URL(import.meta.url))),
      browser: browser.version(), node: process.version, platform: process.platform, architecture: process.arch,
      viewport, deviceScaleFactor: 1, locale: "en-US", reducedMotion: "reduce", measurements,
      images: Object.fromEntries(Object.entries(images).map(([name, bytes]) => [name, hash(bytes)])),
    }, null, 2) + "\n")
  }
  try {
    if (forms) {
      await captureForms(browser, { viewport, themes, geist, css, script, destination, sourceSha256 })
    } else {
      await captureDropdown()
    }
    console.log(destination)
  } finally {
    await browser.close()
  }
} finally {
  await rm(work, { recursive: true, force: true })
}
