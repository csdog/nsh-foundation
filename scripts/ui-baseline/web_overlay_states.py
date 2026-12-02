"""Exercise the production overlay demos in the standalone Web fixture."""

from playwright.async_api import expect


SCENARIOS = {
    "desktop": ("dialog", "dropdown-submenu", "select-alignment"),
    "phone": ("dropdown-submenu",),
}
STATES = {
    "desktop": ("dialog-close-focused", "dialog-focus-restored", "dropdown-submenu-open",
                "select-alignment-on", "select-alignment-off"),
    "phone": ("dropdown-submenu-open",),
}
DESKTOP_CANVAS = (480, 520)


async def dialog_focus(page, surface, capture):
    trigger = surface.get_by_test_id("profile-dialog-trigger")
    panel = page.get_by_role("dialog", name="Edit profile", exact=True)
    close = panel.get_by_test_id("dialog-corner-close")
    await page.keyboard.press("Tab")
    await expect(trigger).to_be_focused()
    await page.keyboard.press("Enter")
    await expect(panel).to_be_visible()
    await page.keyboard.press("Shift+Tab")
    await expect(close).to_be_focused()
    await capture("dialog-close-focused", panel, close)
    await page.keyboard.press("Escape")
    await expect(panel).to_be_hidden()
    await expect(trigger).to_be_focused()
    await capture("dialog-focus-restored", trigger)
    await page.keyboard.press("Enter")
    await expect(panel).to_be_visible()


async def dropdown_submenu(page, surface, profile, capture):
    trigger = surface.get_by_role("button", name="Open", exact=True)
    menu = page.get_by_role("menu")
    invite = menu.get_by_role("menuitem", name="Invite users", exact=True)
    email = menu.get_by_role("menuitem", name="Email", exact=True)
    if profile == "phone":
        await trigger.tap()
        await invite.tap()
        await expect(invite).to_be_hidden()
        await expect(email).to_be_visible()
        await capture("dropdown-submenu-open", menu, email)
        back = menu.get_by_role("menuitem", name="Back", exact=True)
        await expect(back).to_be_visible(timeout=3000)
        await back.tap()
        await expect(email).to_be_hidden()
        await expect(invite).to_be_focused()
        await invite.tap()
        await back.focus()
        await page.keyboard.press("Enter")
        await expect(email).to_be_hidden()
        await expect(invite).to_be_focused()
        await invite.tap()
        await back.focus()
        await page.keyboard.press("Escape")
        await expect(email).to_be_hidden()
        await expect(invite).to_be_focused()
        await invite.tap()
        await email.tap()
        await expect(menu).to_be_hidden()
        await expect(surface.get_by_text("Selected in this preview: Email", exact=True)).to_be_visible()
        return

    parent_menu = menu.filter(has=page.get_by_role("menuitem", name="Invite users", exact=True))
    child_menu = menu.filter(has=page.get_by_role("menuitem", name="Email", exact=True))
    await page.keyboard.press("Tab")
    await expect(trigger).to_be_focused()
    await page.keyboard.press("ArrowDown")
    await expect(parent_menu.get_by_role("menuitem", name="Team", exact=True)).to_be_focused()
    await page.keyboard.press("ArrowDown")
    await expect(invite).to_be_focused()
    await page.keyboard.press("ArrowRight")
    await expect(email).to_be_focused()
    await capture("dropdown-submenu-open", parent_menu, child_menu, email)
    await page.keyboard.press("ArrowLeft")
    await expect(child_menu).to_be_hidden()
    await expect(invite).to_be_focused()
    await page.keyboard.press("ArrowRight")
    await expect(email).to_be_focused()
    await page.keyboard.press("Escape")
    await expect(child_menu).to_be_hidden()
    await expect(invite).to_be_focused()
    await page.keyboard.press("Escape")
    await expect(parent_menu).to_be_hidden()
    await expect(trigger).to_be_focused()


async def select_alignment(page, surface, capture):
    switch = surface.get_by_role("switch", name="Align Item", exact=True)
    trigger = surface.get_by_role("combobox", name="Aligned fruit", exact=True)
    options = page.get_by_role("listbox")
    banana = options.get_by_role("option", name="Banana", exact=True)
    await page.keyboard.press("Tab")
    await expect(switch).to_be_focused()
    await expect(switch).to_have_attribute("aria-checked", "true")
    for aligned in (True, False):
        await page.keyboard.press("Tab")
        await expect(trigger).to_be_focused()
        await expect(trigger).to_contain_text("Banana")
        await page.keyboard.press("ArrowDown")
        await expect(trigger).to_have_attribute("aria-expanded", "true")
        await expect(banana).to_have_attribute("aria-selected", "true")

        anchor, row, popup = await capture(
            "select-alignment-on" if aligned else "select-alignment-off", trigger, banana, options,
        )
        if aligned:
            vertical = min(row["y"] + row["height"], anchor["y"] + anchor["height"]) - max(row["y"], anchor["y"])
            horizontal = min(row["x"] + row["width"], anchor["x"] + anchor["width"]) - max(row["x"], anchor["x"])
            if vertical < min(row["height"], anchor["height"]) / 2 or horizontal <= 0:
                raise ValueError(f"Selected item does not cover its trigger: {row}, {anchor}")
        elif popup["y"] < anchor["y"] + anchor["height"]:
            raise ValueError(f"Unaligned list is not below its trigger: {popup}, {anchor}")
        await page.keyboard.press("Escape")
        await expect(options).to_be_hidden()
        await expect(trigger).to_have_attribute("aria-expanded", "false")
        await expect(trigger).to_be_focused()
        await expect(trigger).to_contain_text("Banana")
        if aligned:
            await page.keyboard.press("Shift+Tab")
            await expect(switch).to_be_focused()
            await page.keyboard.press("Space")
            await expect(switch).to_have_attribute("aria-checked", "false")


async def operate(page, surface, scenario, profile, capture):
    if scenario == "dialog":
        await dialog_focus(page, surface, capture)
    elif scenario == "dropdown-submenu":
        await dropdown_submenu(page, surface, profile, capture)
    elif scenario == "select-alignment":
        await select_alignment(page, surface, capture)
    else:
        raise ValueError(f"Unknown Web overlay scenario: {scenario}")
