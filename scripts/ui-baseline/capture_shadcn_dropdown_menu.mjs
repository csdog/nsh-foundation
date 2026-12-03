#!/usr/bin/env node
import { execFileSync } from "node:child_process"
import { createHash } from "node:crypto"
import { mkdir, mkdtemp, readFile, rm, writeFile } from "node:fs/promises"
import { tmpdir } from "node:os"
import { dirname, join, resolve } from "node:path"
import { pathToFileURL } from "node:url"

const args = process.argv.slice(2)
const submenu = args.at(-1) === "--submenu"
if (submenu) args.pop()
const [output, fixturePath] = args
if (output === "--help") {
  console.log("Usage: node scripts/ui-baseline/capture_shadcn_dropdown_menu.mjs OUTPUT [VISUAL_FIXTURES_JSON] [--submenu]")
  console.log("Install Chromium with playwright-core 1.62.0 first, or set PLAYWRIGHT_EXECUTABLE_PATH.")
  console.log("Set NSH_SHADCN_LOCKFILE to reuse the package-lock.json from a previous capture. --submenu requires the published lock.")
  process.exit(0)
}
if (!output || args.length > 2) throw new Error("Pass an output directory and optionally a visual fixture configuration")

const fixtureKey = submenu ? "dropdown-menu-submenu-child-open" : "dropdown-menu-default-open"
const fixtureFile = fixturePath ?? new URL("./visual-fixtures.json", import.meta.url)
const fixtureBytes = await readFile(fixtureFile)
const { canvas: viewport, themes, shadcn } = JSON.parse(fixtureBytes)["dropdown-menu-default-open"]
if (shadcn.revision !== "0e5b2e621a9ee4cf6a604bbe6c5c0d5b70561eb4"
    || shadcn.path !== "/examples/base/dropdown-menu-demo"
    || viewport.width !== 384 || viewport.height !== 480 || themes.join(",") !== "light,dark") {
  throw new Error("Unexpected pinned Base Nova Dropdown Menu fixture")
}

const destination = resolve(output, "shadcn", "dropdown-menu")
const origin = `https://raw.githubusercontent.com/shadcn-ui/ui/${shadcn.revision}`
const sources = {
  "demo.tsx": submenu ? "apps/v4/examples/base/dropdown-menu-submenu.tsx" : "apps/v4/examples/base/dropdown-menu-demo.tsx",
  "ui/button.tsx": "apps/v4/registry/bases/base/ui/button.tsx",
  "ui/dropdown-menu.tsx": "apps/v4/registry/bases/base/ui/dropdown-menu.tsx",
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
const lockedPackages = publishedLock ? await readFile(publishedLock) : undefined
if (submenu && (!lockedPackages || hash(lockedPackages) !== "72226e8d51b97e69f9ace05eefbf31dc24fec94104b02274ab911b4c985bd000")) {
  throw new Error("The submenu reference requires the published Base Nova package lock")
}
const exampleExport = submenu ? "DropdownMenuSubmenu" : "DropdownMenuDemo"
const anchorPosition = submenu ? { x: 48, y: 224 } : { x: 24, y: 24 }
const rootPosition = submenu ? `position:absolute;left:${anchorPosition.x}px;top:${anchorPosition.y}px` : "margin:24px"
const work = await mkdtemp(join(tmpdir(), "nsh-shadcn-dropdown-"))
const run = (command, args) => execFileSync(command, args, { cwd: work, stdio: "inherit", timeout: 120_000 })

async function captureSubmenu(page, trigger, anchor) {
  const menu = page.getByRole("menu", { exact: true })
  const team = page.getByRole("menuitem", { name: "Team", exact: true })
  const invite = page.getByRole("menuitem", { name: "Invite users", exact: true })
  const email = page.getByRole("menuitem", { name: "Email", exact: true })
  const parent = menu.filter({ has: invite })
  const child = menu.filter({ has: email })
  const waitFocused = (item) => item.and(page.locator(":focus")).waitFor({ state: "visible" })

  await page.keyboard.press("Tab")
  await waitFocused(trigger)
  await page.keyboard.press("ArrowDown")
  await waitFocused(team)
  await page.keyboard.press("ArrowDown")
  await waitFocused(invite)
  await page.keyboard.press("ArrowRight")
  await waitFocused(email)

  const within = (box, container) => box && box.width > 0 && box.height > 0
    && box.x >= container.x && box.y >= container.y
    && box.x + box.width <= container.x + container.width
    && box.y + box.height <= container.y + container.height
  const canvas = { x: 0, y: 0, ...viewport }
  async function completeMenu(panel, rows) {
    const bounds = await panel.boundingBox()
    const contentFits = await panel.evaluate((element) => element.scrollHeight <= element.clientHeight + 1
      && element.scrollWidth <= element.clientWidth + 1)
    if (!within(bounds, canvas) || !contentFits) throw new Error("The entire shadcn menu must fit the reference canvas")
    for (const name of rows) {
      const item = panel.getByRole("menuitem", { name, exact: typeof name === "string" })
      await item.waitFor({ state: "visible" })
      if (!within(await item.boundingBox(), bounds)) throw new Error(`Clipped shadcn menu item: ${name}`)
    }
    return bounds
  }
  const parentPanel = await completeMenu(parent, ["Team", "Invite users", /^New Team(?:\s|$)/])
  const childPanel = await completeMenu(child, ["Email", "Message", "More options", "Advanced..."])
  const inviteAnchor = await invite.boundingBox()
  if (await menu.count() !== 2 || !inviteAnchor || childPanel.x < inviteAnchor.x + inviteAnchor.width - 1
    || parentPanel.y < anchor.y + anchor.height) {
    throw new Error("Expected the parent menu below Open and the submenu alongside it")
  }
  await waitFocused(email)
  const png = await page.screenshot({ animations: "disabled", caret: "hide" })
  await page.keyboard.press("ArrowLeft")
  await child.waitFor({ state: "hidden" })
  await waitFocused(invite)
  return { png, measurements: { trigger: anchor, parentPanel, childPanel, capturedFocus: "Email", restoredFocus: "Invite users" } }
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
  if (lockedPackages) await writeFile(join(work, "package-lock.json"), lockedPackages)
  run("npm", [lockedPackages ? "ci" : "install", "--cache", join(work, "npm-cache"), "--no-audit", "--no-fund"])

  const globals = await readFile(join(work, "globals.css"), "utf8")
  if (!globals.includes('@import "shadcn/tailwind.css";')) throw new Error("Unexpected pinned Tailwind import")
  await writeFile(join(work, "globals.css"), globals.replace(
    '@import "shadcn/tailwind.css";', '@import "./shadcn.css";\n@import "./style-nova.css";',
  ))
  await writeFile(join(work, "main.tsx"), `
    import { createRoot } from "react-dom/client"
    import { ${exampleExport} } from "./demo"
    createRoot(document.getElementById("root")!).render(<${exampleExport} />)
  `)
  // Keep the upstream selector. The standalone wrapper fixes the same preset
  // without Next.js routing and uses the actual version-pinned Lucide SVGs.
  await writeFile(join(work, "icon-config.ts"), 'export function useDesignSystemSearchParams() { return [{ iconLibrary: "lucide" }] }\n')
  await writeFile(join(work, "icon-lucide.tsx"), `
    import { CheckIcon, ChevronRightIcon } from "lucide-react"
    const icons = { CheckIcon, ChevronRightIcon }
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
  try {
    for (const theme of themes) {
      const page = await browser.newPage({ viewport, deviceScaleFactor: 1, locale: "en-US", colorScheme: theme, reducedMotion: "reduce" })
      const html = `<!doctype html><html class="style-nova${theme === "dark" ? " dark" : ""}" lang="en"><head><meta charset="utf-8">
      <style>
        @font-face{font-family:Geist;src:url(data:font/woff2;base64,${geist.toString("base64")}) format("woff2");font-weight:100 900}
        body{--font-sans:Geist,sans-serif;--font-heading:Geist,sans-serif;font-family:var(--font-sans);background:var(--background);color:var(--foreground)}
        #root{${rootPosition};display:flex;align-items:flex-start;justify-content:flex-start}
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
      if (!anchor || anchor.x !== anchorPosition.x || anchor.y !== anchorPosition.y) {
        throw new Error(`Unexpected ${theme} trigger position`)
      }
      if (submenu) {
        const capture = await captureSubmenu(page, trigger, anchor)
        images[`${fixtureKey}-${theme}.png`] = capture.png
        measurements[theme] = capture.measurements
        await page.close()
        continue
      }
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
    if (submenu && (Object.keys(images).length !== themes.length
      || new Set(Object.values(images).map(hash)).size !== themes.length)) {
      throw new Error("Expected a distinct full submenu PNG for each theme")
    }
    for (const [name, bytes] of Object.entries(images)) {
      if (submenu && bytes.subarray(0, 16).toString("hex") !== "89504e470d0a1a0a0000000d49484452") {
        throw new Error(`Invalid PNG signature or header for ${name}`)
      }
      if (bytes.readUInt32BE(16) !== viewport.width || bytes.readUInt32BE(20) !== viewport.height) {
        throw new Error(`Unexpected PNG dimensions for ${name}`)
      }
      await writeFile(join(destination, name), bytes)
    }
    const lock = await readFile(join(work, "package-lock.json"))
    if (submenu && !lock.equals(lockedPackages)) throw new Error("The submenu package lock changed during capture")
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
    console.log(destination)
  } finally {
    await browser.close()
  }
} finally {
  await rm(work, { recursive: true, force: true })
}
