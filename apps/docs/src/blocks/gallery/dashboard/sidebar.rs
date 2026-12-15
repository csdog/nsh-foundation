use components::{
    button::{ButtonSize, ButtonVariant, button},
    dropdown_menu::{
        DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger,
        dropdown_menu_label, dropdown_menu_separator,
    },
};
use nsh_core::{
    SvgPaint,
    element::{ImageSrc, LayoutDirection, StyleRefinement},
    prelude::*,
};

use super::{Dashboard, GEIST, block_icon};

// 24-unit icon paths from Tabler Icons (MIT).
// https://github.com/tabler/tabler-icons
const ACME_MARK: &str = concat!(
    "M5.636 5.636a9 9 0 1 0 12.728 12.728a9 9 0 0 0 -12.728 -12.728z",
    "M16.243 7.757a6 6 0 0 0 -8.486 0",
);
const CREATE: &str = concat!(
    "M4.929 4.929a10 10 0 1 1 14.141 14.141a10 10 0 0 1 -14.14 -14.14zm8.071 4.071a1 1 0 1 0 -2 ",
    "0v2h-2a1 1 0 1 0 0 2h2v2a1 1 0 1 0 2 0v-2h2a1 1 0 1 0 0 -2h-2v-2z",
);
const INBOX: &str = concat!(
    "M3 7a2 2 0 0 1 2 -2h14a2 2 0 0 1 2 2v10a2 2 0 0 1 -2 2h-14a2 2 0 0 1 -2 -2v-10z",
    "M3 7l9 6l9 -6",
);
const DASHBOARD: &str = concat!(
    "M12 13m-2 0a2 2 0 1 0 4 0a2 2 0 1 0 -4 0",
    "M13.45 11.55l2.05 -2.05",
    "M6.4 20a9 9 0 1 1 11.2 0z",
);
const LIFECYCLE: &str = concat!(
    "M13 5h8",
    "M13 9h5",
    "M13 15h8",
    "M13 19h5",
    "M3 4m0 1a1 1 0 0 1 1 -1h4a1 1 0 0 1 1 1v4a1 1 0 0 1 -1 1h-4a1 1 0 0 1 -1 -1z",
    "M3 14m0 1a1 1 0 0 1 1 -1h4a1 1 0 0 1 1 1v4a1 1 0 0 1 -1 1h-4a1 1 0 0 1 -1 -1z",
);
const ANALYTICS: &str = concat!(
    "M3 13a1 1 0 0 1 1 -1h4a1 1 0 0 1 1 1v6a1 1 0 0 1 -1 1h-4a1 1 0 0 1 -1 -1z",
    "M15 9a1 1 0 0 1 1 -1h4a1 1 0 0 1 1 1v10a1 1 0 0 1 -1 1h-4a1 1 0 0 1 -1 -1z",
    "M9 5a1 1 0 0 1 1 -1h4a1 1 0 0 1 1 1v14a1 1 0 0 1 -1 1h-4a1 1 0 0 1 -1 -1z",
    "M4 20h14",
);
const PROJECTS: &str =
    "M5 4h4l3 3h7a2 2 0 0 1 2 2v8a2 2 0 0 1 -2 2h-14a2 2 0 0 1 -2 -2v-11a2 2 0 0 1 2 -2";
const TEAM: &str = concat!(
    "M9 7m-4 0a4 4 0 1 0 8 0a4 4 0 1 0 -8 0",
    "M3 21v-2a4 4 0 0 1 4 -4h4a4 4 0 0 1 4 4v2",
    "M16 3.13a4 4 0 0 1 0 7.75",
    "M21 21v-2a4 4 0 0 0 -3 -3.85",
);
const DATA_LIBRARY: &str = concat!(
    "M12 6m-8 0a8 3 0 1 0 16 0a8 3 0 1 0 -16 0",
    "M4 6v6a8 3 0 0 0 16 0v-6",
    "M4 12v6a8 3 0 0 0 16 0v-6",
);
const MORE: &str = concat!(
    "M5 12m-1 0a1 1 0 1 0 2 0a1 1 0 1 0 -2 0",
    "M12 12m-1 0a1 1 0 1 0 2 0a1 1 0 1 0 -2 0",
    "M19 12m-1 0a1 1 0 1 0 2 0a1 1 0 1 0 -2 0",
);
const REPORTS: &str = concat!(
    "M8 5h-2a2 2 0 0 0 -2 2v12a2 2 0 0 0 2 2h5.697",
    "M18 14v4h4",
    "M18 11v-4a2 2 0 0 0 -2 -2h-2",
    "M8 3m0 2a2 2 0 0 1 2 -2h2a2 2 0 0 1 2 2v0a2 2 0 0 1 -2 2h-2a2 2 0 0 1 -2 -2z",
    "M18 18m-4 0a4 4 0 1 0 8 0a4 4 0 1 0 -8 0",
    "M8 11h4",
    "M8 15h3",
);
const WORD_ASSISTANT: &str = concat!(
    "M14 3v4a1 1 0 0 0 1 1h4",
    "M17 21h-10a2 2 0 0 1 -2 -2v-14a2 2 0 0 1 2 -2h7l5 5v11a2 2 0 0 1 -2 2",
    "M9 12l1.333 5l1.667 -4l1.667 4l1.333 -5",
);
const SETTINGS: &str = concat!(
    "M10.325 4.317c.426 -1.756 2.924 -1.756 3.35 0a1.724 1.724 0 0 0 2.573 1.066c1.543 -.94 3.31 ",
    ".826 2.37 2.37a1.724 1.724 0 0 0 1.065 2.572c1.756 .426 1.756 2.924 0 3.35a1.724 1.724 0 0 0 ",
    "-1.066 2.573c.94 1.543 -.826 3.31 -2.37 2.37a1.724 1.724 0 0 0 -2.572 1.065c-.426 1.756 -2.924 ",
    "1.756 -3.35 0a1.724 1.724 0 0 0 -2.573 -1.066c-1.543 .94 -3.31 -.826 -2.37 -2.37a1.724 1.724 0 ",
    "0 0 -1.065 -2.572c-1.756 -.426 -1.756 -2.924 0 -3.35a1.724 1.724 0 0 0 1.066 -2.573c-.94 ",
    "-1.543 .826 -3.31 2.37 -2.37c1 .608 2.296 .07 2.572 -1.065z",
    "M9 12a3 3 0 1 0 6 0a3 3 0 0 0 -6 0",
);
const HELP: &str = concat!(
    "M12 12m-9 0a9 9 0 1 0 18 0a9 9 0 1 0 -18 0",
    "M12 17l0 .01",
    "M12 13.5a1.5 1.5 0 0 1 1 -1.5a2.6 2.6 0 1 0 -3 -4",
);
const SEARCH: &str = concat!("M10 10m-7 0a7 7 0 1 0 14 0a7 7 0 1 0 -14 0", "M21 21l-6 -6",);
const ACCOUNT: &str = concat!(
    "M12 12m-1 0a1 1 0 1 0 2 0a1 1 0 1 0 -2 0",
    "M12 19m-1 0a1 1 0 1 0 2 0a1 1 0 1 0 -2 0",
    "M12 5m-1 0a1 1 0 1 0 2 0a1 1 0 1 0 -2 0",
);

const INK: AdaptiveColor = AdaptiveColor::rgb(0x000000, 0xfafafa);
const SUBTLE_INK: AdaptiveColor = AdaptiveColor::rgb(0x4b4b4b, 0xb5b5b5);

pub(super) fn sidebar(state: Dashboard, compact: bool) -> View {
    view()
        .role(AccessibilityRole::Navigation)
        .label("Dashboard sidebar")
        .w(px(288.0))
        .flex_shrink_0()
        .h_full()
        .min_h(px(0.0))
        .px_4()
        .py_2()
        .child(
            view()
                .flex_row()
                .items_center()
                .gap_2()
                .px(px(6.0))
                .h(px(32.0))
                .flex_shrink_0()
                .child(block_icon(ACME_MARK, 20.0).text_color(INK))
                .child(
                    text("Acme Inc.")
                        .font_family(GEIST)
                        .text_base()
                        .font_weight(FontWeight::SEMIBOLD)
                        .text_color(INK),
                ),
        )
        .child(
            scroll().flex_1().min_h(px(0.0)).scrollbar(false).child(
                view()
                    .pt_4()
                    .child(quick_actions(state))
                    .child(
                        nav_group(
                            state,
                            [
                                ("Dashboard", DASHBOARD),
                                ("Lifecycle", LIFECYCLE),
                                ("Analytics", ANALYTICS),
                                ("Projects", PROJECTS),
                                ("Team", TEAM),
                            ],
                        )
                        .mt_2(),
                    )
                    .child(
                        view().mt_6().px_2().h(px(32.0)).justify_center().child(
                            text("Documents")
                                .font_family(GEIST)
                                .text_xs()
                                .font_weight(FontWeight::MEDIUM)
                                .text_color(SUBTLE_INK),
                        ),
                    )
                    .child(nav_group(
                        state,
                        [
                            ("Data Library", DATA_LIBRARY),
                            ("Reports", REPORTS),
                            ("Word Assistant", WORD_ASSISTANT),
                            ("More", MORE),
                        ],
                    )),
            ),
        )
        .child(nav_group(
            state,
            [
                ("Settings", SETTINGS),
                ("Get Help", HELP),
                ("Search", SEARCH),
            ],
        ))
        .child(view().mt_4().flex_shrink_0().child(account(state, compact)))
}

fn quick_actions(state: Dashboard) -> View {
    let text_color = AdaptiveColor::rgb(0xfafafa, 0x171717);
    let create_icon = canvas(
        Painter::new()
            .scale(2.0 / 3.0, 2.0 / 3.0)
            .fill_style_from_view(SvgPaint::CurrentColor)
            .fill_svg(CREATE),
    )
    .size(px(16.0))
    .text_color(text_color);
    view()
        .flex_row()
        .gap_2()
        .child(
            button()
                .radius(8.0)
                .accessibility_label("Quick Create")
                .icon_start(create_icon)
                .child(
                    text("Quick Create")
                        .font_family(GEIST)
                        .text_sm()
                        .text_color(text_color),
                )
                .style_with(|style| {
                    row_style(style)
                        .flex_1()
                        .bg(AdaptiveColor::rgb(0x000000, 0xe5e5e5))
                })
                .on_press(move || state.added.update(|amount| *amount += 1)),
        )
        .child(
            button()
                .variant(ButtonVariant::Outline)
                .size(ButtonSize::Icon)
                .radius(8.0)
                .accessibility_label("Inbox")
                .icon_start(block_icon(INBOX, 16.0).text_color(INK))
                .style_with(|style| {
                    style
                        .border_color(AdaptiveColor::rgb(0xe5e5e5, 0x393939))
                        .bg(AdaptiveColor::rgb(0xffffff, 0x212121))
                })
                .on_press(move || state.section.set("Inbox")),
        )
}

fn row_style(style: StyleRefinement) -> StyleRefinement {
    style.border(px(0.0)).px_2().gap_2().justify_start()
}

fn nav_group<const N: usize>(state: Dashboard, links: [(&'static str, &'static str); N]) -> View {
    view()
        .gap_1()
        .flex_shrink_0()
        .children(links.into_iter().map(|(name, path)| {
            let color = if name == "More" { SUBTLE_INK } else { INK };
            button()
                .variant(ButtonVariant::Ghost)
                .radius(8.0)
                .accessibility_label(name)
                .icon_start(block_icon(path, 16.0).text_color(color))
                .child(text(name).font_family(GEIST).text_sm().text_color(color))
                .style_with(move |style| {
                    row_style(style).bg(move || {
                        if state.section.get() == name {
                            super::secondary()
                        } else {
                            AdaptiveColor::TRANSPARENT
                        }
                    })
                })
                .on_press(move || state.section.set(name))
        }))
}

fn account(state: Dashboard, compact: bool) -> DropdownMenu {
    let trigger = button()
        .variant(ButtonVariant::Ghost)
        .radius(8.0)
        .accessibility_label("shadcn account menu")
        .style_with(|style| row_style(style).h(px(48.0)).w_full())
        .child(
            image(ImageSrc::from("asset:/@docs/blocks-avatar-shadcn.png"))
                .size(px(32.0))
                .rounded(px(8.0))
                .grayscale(1.0)
                .flex_shrink_0()
                .accessibility_elements_hidden(true),
        )
        .child(
            view()
                .flex_1()
                .child(
                    text("shadcn")
                        .font_family(GEIST)
                        .text_sm()
                        .font_weight(FontWeight::MEDIUM)
                        .text_color(INK),
                )
                .child(
                    text("m@example.com")
                        .font_family(GEIST)
                        .text_xs()
                        .text_color(AdaptiveColor::rgb(0x4b4b4b, 0xc3c3c3)),
                ),
        )
        .icon_end(block_icon(ACCOUNT, 16.0).text_color(INK));
    let action =
        move |label| DropdownMenuItem::new(label).on_select(move || state.section.set(label));
    DropdownMenu::new(
        DropdownMenuTrigger::render(trigger.surface()),
        DropdownMenuContent::new()
            .width(224)
            .align(Align::End)
            .placement(if compact {
                Placement::Top
            } else {
                Placement::Right
            })
            .child(dropdown_menu_label(
                "shadcn · m@example.com",
                LayoutDirection::Ltr,
            ))
            .child(dropdown_menu_separator())
            .child(action("Upgrade to Pro"))
            .child(dropdown_menu_separator())
            .child(action("Account"))
            .child(action("Billing"))
            .child(action("Notifications"))
            .child(dropdown_menu_separator())
            .child(action("Log out")),
    )
}
