#[path = "auth/mod.rs"]
mod auth_card;
mod code_viewer;
mod dashboard;
use sidebar::settings_dialog;
mod sidebar;

use crate::docs::{DocsPage, charts, component_search, project_credits};
use components::{
    button::{Button, ButtonSize, ButtonVariant, button as empty_button},
    command::CommandDialog,
};

use nsh_core::{
    AccessibilityCurrent, Checked, RevealOptions, ScrollAlignment, SvgPaint, WebElement,
    canvas::{LineCap, LineJoin},
    element::{ClipboardWrite, ImageSrc, StyleRefinement, set_clipboard_text},
    prelude::*,
};

#[derive(Clone, Copy, PartialEq, Eq)]
pub(crate) enum Category {
    Featured,
    Sidebar,
    Login,
    Signup,
}

impl Category {
    const ALL: [Self; 4] = [Self::Featured, Self::Sidebar, Self::Login, Self::Signup];

    fn label(self) -> &'static str {
        match self {
            Self::Featured => "Featured",
            Self::Sidebar => "Sidebar",
            Self::Login => "Login",
            Self::Signup => "Signup",
        }
    }

    fn examples(self) -> &'static [Block] {
        match self {
            Self::Featured => &FEATURED,
            Self::Sidebar => &SIDEBARS,
            Self::Login => &LOGINS,
            Self::Signup => &SIGNUPS,
        }
    }
}

#[derive(Clone, Copy)]
struct Block {
    id: &'static str,
    description: &'static str,
    upstream: &'static str,
    registry: &'static str,
    v0: &'static str,
    light_image: &'static str,
    dark_image: &'static str,
}

macro_rules! example {
    ($id:literal, $desc:literal) => {
        Block {
            id: $id,
            description: $desc,
            upstream: concat!("https://ui.shadcn.com/view/new-york-v4/", $id),
            registry: concat!("https://ui.shadcn.com/r/styles/new-york-v4/", $id, ".json"),
            v0: concat!(
                "https://v0.dev/chat/api/open?url=https://ui.shadcn.com/r/styles/new-york-v4/",
                $id,
                ".json"
            ),
            light_image: concat!("asset:/@docs/blocks/", $id, "-light.png"),
            dark_image: concat!("asset:/@docs/blocks/", $id, "-dark.png"),
        }
    };
}

const SIDEBARS: [Block; 16] = [
    example!(
        "sidebar-01",
        "A simple sidebar with navigation grouped by section"
    ),
    example!("sidebar-02", "A sidebar with collapsible sections"),
    example!("sidebar-03", "A sidebar with submenus"),
    example!("sidebar-04", "A floating sidebar with submenus"),
    example!("sidebar-05", "A sidebar with collapsible submenus"),
    example!("sidebar-06", "A sidebar with submenus as dropdowns"),
    example!("sidebar-07", "A sidebar that collapses to icons"),
    example!("sidebar-08", "An inset sidebar with secondary navigation"),
    example!("sidebar-09", "Collapsible nested sidebars"),
    example!("sidebar-10", "A sidebar in a popover"),
    example!("sidebar-11", "A sidebar with a collapsible file tree"),
    example!("sidebar-12", "A sidebar with a calendar"),
    example!("sidebar-13", "A sidebar in a dialog"),
    example!("sidebar-14", "A sidebar on the right"),
    example!("sidebar-15", "A left and right sidebar"),
    example!("sidebar-16", "A sidebar with a sticky site header"),
];

const LOGINS: [Block; 5] = [
    example!("login-01", "A simple login form"),
    example!("login-02", "A two column login page with a cover image"),
    example!("login-03", "A login page with a muted background color"),
    example!("login-04", "A login page with form and image"),
    example!("login-05", "A simple email-only login page"),
];

const SIGNUPS: [Block; 5] = [
    example!("signup-01", "A simple signup form"),
    example!("signup-02", "A two column signup page with a cover image"),
    example!("signup-03", "A signup page with a muted background color"),
    example!("signup-04", "A signup page with form and image"),
    example!("signup-05", "A simple signup form with social providers"),
];

const FEATURED: [Block; 5] = [
    example!(
        "dashboard-01",
        "A dashboard with sidebar, charts and data table"
    ),
    SIDEBARS[6],
    SIDEBARS[2],
    LOGINS[2],
    LOGINS[3],
];

const GEIST: &str = "Foundation Preview 11";
const GEIST_MONO: &str = "Foundation Preview 12";

fn narrow() -> bool {
    window().width.0 < 768.0
}

fn thumbnail_gallery() -> bool {
    window().width.0 < 1024.0
}

fn surface_width() -> f32 {
    (window().width.0 - if thumbnail_gallery() { 48.0 } else { 80.0 }).clamp(0.0, 1336.0)
}

// The desktop gallery leaves a gutter at the right edge of its scroll area.
const DESKTOP_GALLERY_GUTTER: f32 = 12.0;
const FRAME_BORDER: f32 = 1.0;

fn preview_width(size: Signal<Option<f32>>) -> f32 {
    let available = (surface_width() - DESKTOP_GALLERY_GUTTER - FRAME_BORDER * 2.0).max(0.0);
    size.get().unwrap_or(available).min(available)
}

fn background() -> AdaptiveColor {
    AdaptiveColor::new(rgb(0xffffff), rgb(0x0a0a0a))
}

fn foreground() -> AdaptiveColor {
    AdaptiveColor::new(rgb(0x0a0a0a), rgb(0xfafafa))
}

fn muted() -> AdaptiveColor {
    AdaptiveColor::new(rgb(0x737373), rgb(0xa3a3a3))
}

fn secondary() -> AdaptiveColor {
    AdaptiveColor::new(rgb(0xf2f2f2), rgb(0x262626))
}

fn border() -> AdaptiveColor {
    AdaptiveColor::new(rgb(0xe5e5e5), rgb(0x292929))
}

fn button(label: &'static str, variant: ButtonVariant) -> Button {
    Button::new(label)
        .variant(variant)
        .radius(999.0)
        .style_with(move |style| {
            let style = style
                .font_family(GEIST)
                .text_size(px(14.0))
                .font_weight(FontWeight::MEDIUM);
            match variant {
                ButtonVariant::Default => style
                    .bg(AdaptiveColor::new(rgb(0x080808), rgb(0xfafafa)))
                    .text_color(AdaptiveColor::new(rgb(0xfafafa), rgb(0x080808))),
                ButtonVariant::Secondary => style.bg(secondary()).text_color(foreground()),
                _ => style.text_color(foreground()),
            }
        })
}

#[derive(Clone, Copy, PartialEq)]
enum StandalonePreview {
    Dashboard,
    Auth(auth_card::AuthExample),
    Sidebar(sidebar::Layout),
    Inbox,
    Settings,
    Projects(sidebar::projects::Layout),
}

impl StandalonePreview {
    fn from_id(id: &str) -> Option<Self> {
        match id {
            "dashboard-01" => Some(Self::Dashboard),
            "sidebar-09" => Some(Self::Inbox),
            "sidebar-13" => Some(Self::Settings),
            _ => sidebar::projects::Layout::from_id(id)
                .map(Self::Projects)
                .or_else(|| sidebar::Layout::from_id(id).map(Self::Sidebar))
                .or_else(|| auth_card::AuthExample::from_id(id).map(Self::Auth)),
        }
    }
}

#[derive(Clone, Copy, PartialEq)]
pub(crate) struct Preview(StandalonePreview);

impl Preview {
    pub(crate) fn from_address(address: &str) -> Option<Self> {
        let address = address.split('#').next()?;
        let (_, query) = address.split_once('?')?;
        url::form_urlencoded::parse(query.as_bytes())
            .filter(|(key, _)| key == "preview")
            .find_map(|(_, id)| StandalonePreview::from_id(&id).map(Self))
    }
}

pub(crate) fn page(
    preview: Signal<Option<Preview>>,
    category: impl Fn() -> Category + Copy + 'static,
    navigate: impl Fn(DocsPage) + Copy + 'static,
    toggle_theme: impl Fn() + Copy + 'static,
) -> View {
    view().flex_1().min_h(px(0.0)).child(dynamic(move || {
        match preview.get().map(|preview| preview.0) {
            Some(StandalonePreview::Dashboard) => {
                return dashboard::preview(|| window().width.0)
                    .flex_1()
                    .min_h(px(0.0))
                    .into_element();
            }
            Some(StandalonePreview::Auth(example)) => {
                return scroll()
                    .flex_1()
                    .min_h(px(0.0))
                    .scrollbar(false)
                    .child(
                        example
                            .preview(|| window().width.0)
                            .min_h(|| window().height)
                            .test_id("blocks-auth-fixture"),
                    )
                    .into_element();
            }
            Some(StandalonePreview::Sidebar(layout)) => {
                return sidebar::surface(layout, || window().width.0, || window().height.0)
                    .into_element();
            }
            Some(StandalonePreview::Inbox) => {
                return sidebar::inbox::preview(|| window().width.0, || window().height.0)
                    .into_element();
            }
            Some(StandalonePreview::Settings) => {
                return settings_dialog::preview(|| window().width.0, || window().height.0)
                    .into_element();
            }
            Some(StandalonePreview::Projects(layout)) => {
                return sidebar::projects::preview(
                    layout,
                    || window().width.0,
                    || window().height.0,
                )
                .into_element();
            }
            None => {}
        }
        gallery(category, navigate, toggle_theme).into_element()
    }))
}

fn gallery(
    category: impl Fn() -> Category + Copy + 'static,
    navigate: impl Fn(DocsPage) + Copy + 'static,
    toggle_theme: impl Fn() + Copy + 'static,
) -> View {
    let gallery_scroll = element_ref();
    let categories = element_ref();
    let search_open = signal(false);
    let wide_footer = || window().width.0 >= 1280.0;
    let select = move |category| navigate(DocsPage::Blocks(category));
    let open_docs = move || navigate(DocsPage::Drawer);
    let open_trace = move || navigate(DocsPage::Trace);

    view()
        .test_id("blocks-gallery")
        .flex_1()
        .min_h(px(0.0))
        .bg(background())
        .text_color(foreground())
        .child(header(navigate, toggle_theme, search_open))
        .child(
            scroll()
                .element_ref(&gallery_scroll)
                .flex_1()
                .min_h(px(0.0))
                .child(
                    view()
                        .items_center()
                        .w_full()
                        .child(hero(categories, open_docs, open_trace))
                        .child(
                            view()
                                .w(|| px(surface_width()))
                                .pr(|| {
                                    px(if thumbnail_gallery() {
                                        0.0
                                    } else {
                                        DESKTOP_GALLERY_GUTTER
                                    })
                                })
                                .child(category_bar(category, select, categories))
                                .child(dynamic(move || {
                                    let examples = category().examples();
                                    let mut cards = view()
                                        .test_id("blocks-examples")
                                        .gap(|| px(if thumbnail_gallery() { 48.0 } else { 102.0 }));
                                    for &block in examples {
                                        cards = cards.child(example_card(block));
                                    }
                                    cards
                                })),
                        )
                        .child(
                            view()
                                .test_id("blocks-gallery-footer")
                                .w_full()
                                .items_center()
                                .pt(move || {
                                    px(
                                        if !thumbnail_gallery() && category() != Category::Featured
                                        {
                                            46.0
                                        } else {
                                            0.0
                                        },
                                    )
                                })
                                .child(when(
                                    move || category() == Category::Featured,
                                    move || {
                                        view()
                                            .w_full()
                                            .items_center()
                                            .style_when(thumbnail_gallery, |row| {
                                                row.mt(px(48.0)).py(px(24.0)).bg(
                                                    AdaptiveColor::new(
                                                        rgb(0xfcfcfc),
                                                        rgb(0x0f0f0f),
                                                    ),
                                                )
                                            })
                                            .style_when(
                                                || !thumbnail_gallery(),
                                                |row| row.h(px(226.0)).pt(px(118.0)),
                                            )
                                            .child(
                                                button(
                                                    "Browse more blocks",
                                                    ButtonVariant::Outline,
                                                )
                                                .size(ButtonSize::Large)
                                                .radius(8.0)
                                                .style_with(|style| {
                                                    style
                                                        .font_family(GEIST)
                                                        .bg(AdaptiveColor::new(
                                                            rgb(0xffffff),
                                                            rgb(0x191919),
                                                        ))
                                                        .border_color(border())
                                                        .shadow_xs()
                                                })
                                                .on_press(move || {
                                                    select(Category::Sidebar);
                                                    gallery_scroll
                                                        .scroll_to(point(px(0.0), px(0.0)), false);
                                                }),
                                            )
                                    },
                                ))
                                .child(
                                    view()
                                        .web_element(WebElement::Footer)
                                        .test_id("blocks-credits")
                                        .w_full()
                                        .justify_center()
                                        .min_h(move || px(if wide_footer() { 96.0 } else { 56.0 }))
                                        .px(move || px(if wide_footer() { 24.0 } else { 16.0 }))
                                        .bg(AdaptiveColor::new(rgb(0xfcfcfc), rgb(0x0f0f0f)))
                                        .child(project_credits()),
                                ),
                        ),
                ),
        )
        .child(
            CommandDialog::new(search_open, move || component_search(navigate)).shortcut("mod+k"),
        )
}

fn header(
    navigate: impl Fn(DocsPage) + Copy + 'static,
    toggle_theme: impl Fn() + Copy + 'static,
    search_open: Signal<bool>,
) -> View {
    let menu = signal(false);
    let compact_nav = || window().width.0 < 1024.0;
    let open_docs = move || navigate(DocsPage::Drawer);
    let open_relay = move || navigate(DocsPage::Relay);
    let open_create = move || navigate(DocsPage::Create);
    let open_blocks = move || navigate(DocsPage::Blocks(Category::Featured));
    let open_charts = move || navigate(DocsPage::Charts(charts::Category::Area));
    let open_typeset = move || navigate(DocsPage::Typeset);

    view()
        .flex_shrink_0()
        .child(
            view()
                .h(move || px(if compact_nav() { 56.0 } else { 64.0 }))
                .px(|| px(if window().width.0 < 360.0 { 16.0 } else { 24.0 }))
                .flex_row()
                .items_center()
                .justify_between()
                .child(when(compact_nav, move || {
                    empty_button()
                        .accessibility_label("Menu")
                        .variant(ButtonVariant::Ghost)
                        .icon_start(toolbar_icon("M1 8h22M1 16h22"))
                        .child(
                            text("Menu")
                                .font_family(GEIST)
                                .text_size(px(18.0))
                                .font_weight(FontWeight::MEDIUM),
                        )
                        .style_with(|style| {
                            style.h(px(32.0)).px(px(0.0)).border(px(0.0)).gap(px(10.0))
                        })
                        .on_press(move || menu.update(|open| *open = !*open))
                        .accessibility_state(move || AccessibilityState {
                            expanded: Some(menu.get()),
                            ..Default::default()
                        })
                }))
                .child(when(
                    move || !compact_nav(),
                    move || {
                        view()
                            .flex_row()
                            .items_center()
                            .child(button("Home", ButtonVariant::Ghost).on_press(open_docs))
                            .child(button("Docs", ButtonVariant::Ghost).on_press(open_docs))
                            .child(button("Components", ButtonVariant::Ghost).on_press(open_docs))
                            .child(button("Blocks", ButtonVariant::Ghost).on_press(open_blocks))
                            .child(button("Charts", ButtonVariant::Ghost).on_press(open_charts))
                            .child(button("Relay", ButtonVariant::Ghost).on_press(open_relay))
                            .child(button("Typeset", ButtonVariant::Ghost).on_press(open_typeset))
                            .child(button("Create", ButtonVariant::Ghost).on_press(open_create))
                    },
                ))
                .child(header_actions(toggle_theme, open_create, search_open)),
        )
        .child(when(
            move || compact_nav() && menu.get(),
            move || {
                view()
                    .role(AccessibilityRole::Navigation)
                    .label("Documentation")
                    .px_4()
                    .pb_3()
                    .child(button("Components", ButtonVariant::Ghost).on_press(open_docs))
                    .child(button("Blocks", ButtonVariant::Ghost).on_press(move || {
                        menu.set(false);
                        open_blocks();
                    }))
                    .child(
                        button("Search components", ButtonVariant::Ghost).on_press(move || {
                            menu.set(false);
                            search_open.set(true);
                        }),
                    )
                    .child(button("Charts", ButtonVariant::Ghost).on_press(open_charts))
                    .child(button("Relay chat demo", ButtonVariant::Ghost).on_press(open_relay))
                    .child(button("Typeset", ButtonVariant::Ghost).on_press(open_typeset))
                    .child(button("Create", ButtonVariant::Ghost).on_press(open_create))
            },
        ))
}

fn header_actions(
    toggle_theme: impl Fn() + 'static,
    open_create: impl Fn() + 'static,
    search_open: Signal<bool>,
) -> View {
    let divider = || view().w(px(1.0)).h(px(16.0)).bg(border());
    view()
        .flex_row()
        .items_center()
        .gap(px(8.0))
        .child(when(
            || !narrow(),
            move || {
                button("Search components…", ButtonVariant::Secondary)
                    .accessibility_label("Search components")
                    .radius(10.0)
                    .style_with(|style| {
                        style
                            .w(|| {
                                px(match window().width.0 {
                                    width if width < 1024.0 => 192.0,
                                    width if width < 1280.0 => 160.0,
                                    _ => 256.0,
                                })
                            })
                            .h(px(32.0))
                            .px(px(12.0))
                            .justify_start()
                            .font_family(GEIST)
                            .bg(AdaptiveColor::rgb(0xf5f5f5, 0x171717))
                            .text_color(AdaptiveColor::rgb(0x000000, 0xfafafa))
                    })
                    .on_press(move || search_open.set(true))
            },
        ))
        .child(when(
            || window().width.0 >= 1024.0,
            move || divider().ml(px(8.0)),
        ))
        .child(
            empty_button()
                .accessibility_label("GitHub")
                .variant(ButtonVariant::Ghost)
                .icon_start(
                    canvas(
                        Painter::new()
                            .fill_style_from_view(SvgPaint::CurrentColor)
                            .fill_svg(crate::docs::GITHUB_ICON),
                    )
                    .size(px(16.0)),
                )
                .style_with(|style| {
                    style
                        .w(|| {
                            px(if window().width.0 < 360.0 {
                                56.0
                            } else {
                                71.34
                            })
                        })
                        .h(px(32.0))
                        .border(px(0.0))
                        .px(px(10.0))
                        .text_color(AdaptiveColor::rgb(0x000000, 0xffffff))
                        .justify_start()
                })
                .href("https://github.com/csdog/nsh-foundation"),
        )
        .child(divider())
        .child(
            empty_button()
                .accessibility_label("Theme")
                .variant(ButtonVariant::Ghost)
                .radius(8.0)
                .icon_start(block_icon(
                    concat!(
                        "M12 12m-9 0a9 9 0 1 0 18 0a9 9 0 1 0-18 0 ",
                        "M12 3v18 M12 9l4.65-4.65 M12 14.3l7.37-7.37 M12 19.6l8.85-8.85"
                    ),
                    18.0,
                ))
                .style_with(|style| {
                    style
                        .w(px(32.0))
                        .h(px(32.0))
                        .px(px(0.0))
                        .text_color(AdaptiveColor::rgb(0x000000, 0xffffff))
                })
                .on_press(toggle_theme),
        )
        .child(divider())
        .child(
            empty_button()
                .accessibility_label("New")
                .icon_start(block_icon("M12 4v16M20 12H4", 14.0))
                .child(
                    text("New")
                        .font_family(GEIST)
                        .font_weight(FontWeight::MEDIUM)
                        .text_size(px(12.8)),
                )
                .radius(10.0)
                .style_with(|style| {
                    style
                        .w(px(67.06))
                        .h(px(31.0))
                        .gap(px(4.0))
                        .px(px(8.0))
                        .bg(AdaptiveColor::rgb(0x000000, 0xe5e5e5))
                        .text_color(AdaptiveColor::rgb(0xfafafa, 0x171717))
                })
                .on_press(open_create),
        )
}

fn hero(
    categories: ElementRef,
    open_docs: impl Fn() + Copy + 'static,
    open_trace: impl Fn() + 'static,
) -> View {
    let wide = || window().width.0 >= 1280.0;
    let secondary_background = AdaptiveColor::rgb(0xf5f5f5, 0x262626);
    let secondary_text = AdaptiveColor::rgb(0x171717, 0xfafafa);
    let compact_copy = || window().width.0 < 640.0;
    let spacing = || {
        px(match window().width.0 {
            width if width < 768.0 => 32.0,
            width if width < 1024.0 => 64.0,
            _ => 80.0,
        })
    };
    view()
        .test_id("blocks-hero")
        .items_center()
        .w_full()
        .px(px(32.0))
        .pt(spacing)
        .pb(spacing)
        .child(
            button("Trace, Code Block and AI Elements", ButtonVariant::Secondary)
                .size(ButtonSize::ExtraSmall)
                .icon_end(block_icon("M5 12h14m-7-7 7 7-7 7", 12.0))
                .style_with(move |style| {
                    style
                        .bg(secondary_background)
                        .text_color(secondary_text)
                        .w(px(228.5))
                        .h(px(22.0))
                        .px(px(8.0))
                        .gap(px(4.0))
                        .font_family(GEIST)
                        .text_size(px(12.0))
                })
                .on_press(open_trace),
        )
        .child(
            text("Building Blocks for the Web")
                .mt(move || px(if wide() { 16.0 } else { 8.0 }))
                .max_w(|| px(if window().width.0 < 441.0 { 240.0 } else { 768.0 }))
                .role(AccessibilityRole::Header)
                .font_family(GEIST)
                .font_weight(FontWeight::SEMIBOLD)
                .text_color(AdaptiveColor::rgb(0x000000, 0xe5e5e5))
                .text_center()
                .style_when(narrow, |style| style.translate_y(px(-1.0)))
                .text_size(move || px(if wide() { 48.0 } else { 30.0 }))
                .letter_spacing(move || px(if wide() { -2.4 } else { -0.75 }))
                .line_height(|| {
                    px(match window().width.0 {
                        width if width < 1024.0 => 36.0,
                        width if width < 1280.0 => 33.0,
                        _ => 52.8,
                    })
                }),
        )
        .child(
            text("Clean, modern building blocks. Copy and paste into your apps. Works with all React frameworks. Open Source. Free forever.")
                .mt(move || px(if wide() { 16.0 } else { 8.0 }))
                .max_w(px(540.0))
                .font_family(GEIST)
                .text_color(AdaptiveColor::rgb(0x000000, 0xfafafa))
                .text_center()
                .translate_y(px(-1.0))
                .text_size(move || px(if compact_copy() { 16.0 } else { 18.0 }))
                .line_height(move || px(if compact_copy() { 24.0 } else { 28.0 })),
        )
        .child(
            view()
                .mt(move || px(if wide() { 24.0 } else { 16.0 }))
                .flex_row()
                .items_center()
                .gap_2()
                .style_when(compact_copy, |style| style.gap(px(10.0)))
                .child(
                    button("Browse Blocks", ButtonVariant::Default)
                        .style_with(move |style| {
                            style
                                .w(move || px(if compact_copy() { 121.0 } else { 123.0 }))
                                .h(move || px(if compact_copy() { 33.0 } else { 35.0 }))
                                .px(px(12.0))
                                .font_family(GEIST)
                                .bg(AdaptiveColor::rgb(0x000000, 0xe5e5e5))
                                .text_color(AdaptiveColor::rgb(0xfafafa, 0x171717))
                        })
                        .on_press(move || reveal_categories(categories)),
                )
                .child(
                    button("View Components", ButtonVariant::Secondary)
                        .style_with(move |style| {
                            style
                                .w(move || px(if compact_copy() { 143.0 } else { 145.0 }))
                                .h(px(36.0))
                                .px(px(12.0))
                                .font_family(GEIST)
                                .bg(secondary_background)
                                .text_color(secondary_text)
                        })
                        .on_press(open_docs),
                ),
        )
}

fn reveal_categories(categories: ElementRef) {
    categories.reveal(
        RevealOptions::default()
            .vertical(ScrollAlignment::Start)
            .animated(!reduce_motion()),
    );
}

fn category_bar(
    category: impl Fn() -> Category + Copy + 'static,
    select: impl Fn(Category) + Copy + 'static,
    categories: ElementRef,
) -> View {
    let mut options = view().flex_row();
    // Web rounds each measured text box up. Give back the fraction after
    // each label so the following categories keep their natural positions.
    for item in Category::ALL {
        let rounding = signal(0.0);
        options = options.child(
            empty_button()
                .variant(ButtonVariant::Ghost)
                .radius(999.0)
                .accessibility_label(item.label())
                .child(
                    text(item.label())
                        .on_text_layout(move |geometry| {
                            if cfg!(target_arch = "wasm32")
                                && let Some(line) = geometry.lines().first()
                            {
                                let width = line.width.0;
                                let excess = width.ceil() - width;
                                if rounding.get_untracked() != excess {
                                    rounding.set(excess);
                                }
                            }
                        })
                        .font_family(GEIST)
                        .text_size(px(16.0))
                        .font_weight(FontWeight::MEDIUM)
                        .text_color(move || {
                            if category() == item {
                                AdaptiveColor::rgb(0x000000, 0xfafafa)
                            } else {
                                muted()
                            }
                        }),
                )
                .style_with(move |style| {
                    style
                        .h(px(28.0))
                        .px(px(16.0))
                        .border(px(0.0))
                        .mr(move || px(-rounding.get()))
                })
                .on_press(move || select(item))
                .accessibility_state(move || AccessibilityState {
                    current: (category() == item).then_some(AccessibilityCurrent::Page),
                    ..Default::default()
                }),
        );
    }
    view()
        .element_ref(&categories)
        .test_id("blocks-categories")
        .role(AccessibilityRole::Navigation)
        .label("Block categories")
        .flex_row()
        .justify_between()
        .items_center()
        .mt(px(12.0))
        .min_h(px(40.0))
        .mb(|| {
            px(match window().width.0 {
                width if width < 768.0 => 8.0,
                width if width < 1024.0 => 56.0,
                _ => 68.0,
            })
        })
        .child(
            scroll()
                .test_id("blocks-category-scroll")
                .horizontal()
                .scrollbar(false)
                .flex_1()
                .min_w(px(0.0))
                .h(px(28.0))
                .style_when(thumbnail_gallery, |style| style.translate_y(px(-3.0)))
                .child(options),
        )
        .child(when(
            || !thumbnail_gallery(),
            move || {
                button("Browse all blocks", ButtonVariant::Secondary)
                    .style_with(|style| {
                        style
                            .w(px(141.0))
                            .h(px(32.0))
                            .mr(px(16.0))
                            .font_family(GEIST)
                            .bg(AdaptiveColor::rgb(0xf5f5f5, 0x262626))
                            .text_color(AdaptiveColor::rgb(0x171717, 0xfafafa))
                    })
                    .on_press(move || {
                        select(Category::Sidebar);
                        reveal_categories(categories);
                    })
            },
        ))
}

fn frame_style(style: StyleRefinement) -> StyleRefinement {
    style
        .border(px(FRAME_BORDER))
        .border_color(border())
        .rounded(px(16.0))
        .overflow_hidden()
        .bg(background())
}

fn preview_tab(label: &'static str, code: bool, show_code: Signal<bool>) -> View {
    button(label, ButtonVariant::Ghost)
        .size(ButtonSize::ExtraSmall)
        .radius(6.0)
        .style_with(move |style| {
            style
                .w(px(63.0))
                .h(px(24.0))
                .font_family(GEIST)
                .text_size(px(12.0))
                .bg(move || {
                    if show_code.get() == code {
                        AdaptiveColor::new(rgb(0xffffff), rgb(0x2f2f2f))
                    } else {
                        AdaptiveColor::TRANSPARENT
                    }
                })
                .border_color(move || {
                    if show_code.get() == code {
                        AdaptiveColor::new(rgb(0xe5e5e5), rgb(0x444444))
                    } else {
                        AdaptiveColor::TRANSPARENT
                    }
                })
                .text_color(move || {
                    if show_code.get() == code {
                        AdaptiveColor::rgb(0x000000, 0xfafafa)
                    } else {
                        AdaptiveColor::rgb(0x666666, 0xa1a1a1)
                    }
                })
        })
        .on_press(move || show_code.set(code))
        .accessibility_state(move || AccessibilityState {
            pressed: Some(if show_code.get() == code {
                Checked::True
            } else {
                Checked::False
            }),
            ..Default::default()
        })
}

fn toolbar_icon(path: &'static str) -> CanvasView {
    block_icon(path, 16.0)
}

fn block_icon(path: &'static str, size: f32) -> CanvasView {
    canvas(
        Painter::new()
            .scale(size / 24.0, size / 24.0)
            .stroke_style_from_view(SvgPaint::CurrentColor)
            .line_width(2.0)
            .line_cap(LineCap::Round)
            .line_join(LineJoin::Round)
            .stroke_svg(path),
    )
    .size(px(size))
}

fn open_in_v0(address: &'static str) -> View {
    const V0_MARK: &str = concat!(
        "M23.3919 0H32.9188C36.7819 0 39.9136 3.13165 39.9136 6.99475V16.0805H36.0006V6.99475",
        "C36.0006 6.90167 35.9969 6.80925 35.9898 6.71766L26.4628 16.079",
        "C26.4949 16.08 26.5272 16.0805 26.5595 16.0805H36.0006V19.7762H26.5595",
        "C22.6964 19.7762 19.4788 16.6139 19.4788 12.7508V3.68923H23.3919V12.7508",
        "C23.3919 12.9253 23.4054 13.0977 23.4316 13.2668L33.1682 3.6995",
        "C33.0861 3.6927 33.003 3.68923 32.9188 3.68923H23.3919V0Z",
        "M13.7688 19.0956L0 3.68759H5.53933L13.6231 12.7337V3.68759H17.7535V17.5746",
        "C17.7535 19.6705 15.1654 20.6584 13.7688 19.0956Z",
    );

    button("Open in", ButtonVariant::Default)
        .accessibility_label("Open in v0")
        .radius(8.0)
        .icon_end(
            canvas(
                Painter::new()
                    .translate(0.0, 5.0)
                    .scale(0.5, 0.5)
                    .fill_style_from_view(SvgPaint::CurrentColor)
                    .fill_svg(V0_MARK),
            )
            .size(px(20.0)),
        )
        .style_with(|style| {
            style
                .w(px(94.0))
                .h(px(29.0))
                .px(px(10.0))
                .border(px(0.0))
                .font_family(GEIST)
                .bg(AdaptiveColor::rgb(0x000000, 0xe5e5e5))
                .text_color(AdaptiveColor::rgb(0xfafafa, 0x171717))
        })
        .href(address)
}

// The mobile gallery clamps a wrapped line, so the ellipsis follows the
// last complete word. Keep native truncation as a fallback for long words.
fn mobile_caption(description: &str, width: f32) -> String {
    const FONT: &str = r#"500 14px "Foundation Preview 11""#;
    let full = format!("{description}.");
    if width > 0.0 && measure_text(FONT, &full).0 > width {
        for (end, _) in description.rmatch_indices(' ') {
            let candidate = format!("{}…", &description[..end]);
            if measure_text(FONT, &candidate).0.round() <= width {
                return candidate;
            }
        }
    }
    full
}

fn example_card(block: Block) -> View {
    let show_code = signal(false);
    let selected_file = signal(0);
    let copied = signal(false);
    let size = signal(None::<f32>);
    let preview_generation = signal(0_u64);
    let preview_height = if block.id == "dashboard-01" {
        1000.0
    } else {
        930.0
    };
    let install = format!("npx shadcn add {}", block.id);

    view()
        .test_id(block.id)
        .gap_2()
        .child(when(thumbnail_gallery, move || {
            let caption_width = signal(0.0);
            view()
                .gap_2()
                .child(
                    view()
                        .px_2()
                        .flex_row()
                        .justify_between()
                        .items_center()
                        .gap(px(8.0))
                        .child(
                            text(move || mobile_caption(block.description, caption_width.get()))
                                .on_layout(move |bounds: &Bounds<Points>| {
                                    if caption_width.get_untracked() != bounds.size.width.0 {
                                        caption_width.set(bounds.size.width.0);
                                    }
                                })
                                .flex_1()
                                .min_w(px(0.0))
                                .font_family(GEIST)
                                .text_sm()
                                .font_weight(FontWeight::MEDIUM)
                                .truncate(),
                        )
                        .child(
                            text(block.id)
                                .test_id("block-mobile-slug")
                                .text_xs()
                                .font_family(GEIST_MONO)
                                .text_color(muted())
                                .flex_shrink_0(),
                        ),
                )
                .child(
                    view()
                        .role(AccessibilityRole::Link)
                        .label(block.description)
                        .focusable(true)
                        .on_press(move || {
                            let _ = open_url(block.upstream);
                        })
                        .style_with(|style| frame_style(style).rounded(px(12.0)))
                        .h(|| {
                            let border_width = FRAME_BORDER * 2.0;
                            px((surface_width() - border_width).max(0.0) * 0.625 + border_width)
                        })
                        .child(
                            image(move || {
                                ImageSrc::from(if dark() {
                                    block.dark_image
                                } else {
                                    block.light_image
                                })
                            })
                            .w_full()
                            .h_full()
                            .accessibility_elements_hidden(true),
                        ),
                )
        }))
        .child(when(
            || !thumbnail_gallery(),
            move || {
                let install = install.clone();
                let install_label = install.clone();
                let separator = || {
                    view()
                        .w(px(1.0))
                        .h(px(16.0))
                        .flex_shrink_0()
                        .bg(AdaptiveColor::rgb(0xe5e5e5, 0x222323))
                };
                let mut devices = view()
                    .test_id("blocks-preview-widths")
                    .flex_row()
                    .items_center()
                    .gap(px(4.0))
                    .p(px(3.0))
                    .border(px(1.0))
                    .border_color(border())
                    .rounded(px(8.0));
                for (label, width, path) in [
                    ("Desktop", None, "M4 3h16a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2z M8 21h8 M12 17v4"),
                    ("Tablet", Some(768.0), "M6 2h12a2 2 0 0 1 2 2v16a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2z M12 18h.01"),
                    ("Phone", Some(390.0), "M7 2h10a2 2 0 0 1 2 2v16a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2z M12 18h.01"),
                ] {
                    let selected = move || size.get() == width;
                    devices = devices.child(
                        empty_button()
                            .accessibility_label(label)
                            .variant(ButtonVariant::Ghost)
                            .size(ButtonSize::IconExtraSmall)
                            .radius(6.0)
                            .icon_start(toolbar_icon(path))
                            .style_with(move |style| {
                                style
                                    .border(px(0.0))
                                    .text_color(move || {
                                        if selected() {
                                            AdaptiveColor::rgb(0x171717, 0xfafafa)
                                        } else {
                                            AdaptiveColor::rgb(0x000000, 0xffffff)
                                        }
                                    })
                                    .bg(move || {
                                        if selected() { AdaptiveColor::rgb(0xf5f5f5, 0x404040) } else { AdaptiveColor::TRANSPARENT }
                                    })
                            })
                            .on_press(move || size.set(width))
                            .accessibility_state(move || AccessibilityState {
                                pressed: Some(if selected() { Checked::True } else { Checked::False }),
                                ..Default::default()
                            }),
                    );
                }
                devices = devices
                    .child(separator())
                    .child(
                        empty_button()
                            .accessibility_label("Open in New Tab")
                            .variant(ButtonVariant::Ghost)
                            .size(ButtonSize::IconExtraSmall)
                            .radius(6.0)
                            .style_with(|style| style.border(px(0.0)).text_color(AdaptiveColor::rgb(0x000000, 0xffffff)))
                            .icon_start(toolbar_icon(
                                "M3 7V5a2 2 0 0 1 2-2h2 M17 3h2a2 2 0 0 1 2 2v2 M21 17v2a2 2 0 0 1-2 2h-2 M7 21H5a2 2 0 0 1-2-2v-2 M8 8h8a1 1 0 0 1 1 1v6a1 1 0 0 1-1 1H8a1 1 0 0 1-1-1V9a1 1 0 0 1 1-1z",
                            ))
                            .href(block.upstream),
                    )
                    .child(separator())
                    .child(
                        empty_button()
                            .accessibility_label("Refresh Preview")
                            .variant(ButtonVariant::Ghost)
                            .size(ButtonSize::IconExtraSmall)
                            .radius(6.0)
                            .style_with(|style| style.border(px(0.0)).text_color(AdaptiveColor::rgb(0x000000, 0xffffff)))
                            .icon_start(toolbar_icon(
                                "M21 12a9 9 0 1 1-9-9c2.52 0 4.93 1 6.74 2.74L21 8 M21 3v5h-5",
                            ))
                            .on_press(move || {
                                preview_generation.update(|generation| *generation += 1);
                            }),
                    );

                view()
                    .gap_2()
                    .child(
                        view()
                            .test_id("blocks-example-toolbar")
                            .h(px(32.0))
                            .translate_y(px(-8.0))
                            .flex_row()
                            .items_center()
                            .justify_between()
                            .gap_2()
                            .pl(px(8.0))
                            .pr(px(24.0 - DESKTOP_GALLERY_GUTTER))
                            .child(
                                view()
                                    .flex_row()
                                    .items_center()
                                    .gap_4()
                                    .flex_1()
                                    .min_w(px(0.0))
                                    .overflow_hidden()
                                    .child(
                                        view()
                                            .flex_row()
                                            .flex_shrink_0()
                                            .p_1()
                                            .rounded(px(10.0))
                                            .bg(AdaptiveColor::rgb(0xf5f5f5, 0x262626))
                                            .child(preview_tab("Preview", false, show_code))
                                            .child(preview_tab("Code", true, show_code)),
                                    )
                                    .child(separator())
                                    .child(
                                        text(block.description)
                                            .font_family(GEIST)
                                            .font_weight(FontWeight::MEDIUM)
                                            .text_color(AdaptiveColor::rgb(0x000000, 0xffffff))
                                            .text_sm()
                                            .truncate()
                                            .min_w(px(0.0)),
                                    ),
                            )
                            .child(
                                view()
                                    .flex_row()
                                    .items_center()
                                    .gap_2()
                                    .flex_shrink_0()
                                    .child(devices)
                                    .child(separator().mx_1())
                                    .child(
                                        Button::new(install)
                                        .accessibility_label(move || {
                                            if copied.get() {
                                                SharedString::from("Copied")
                                            } else {
                                                SharedString::from(install_label.clone())
                                            }
                                        })
                                        .variant(ButtonVariant::Outline)
                                        .radius(8.0)
                                        .icon_start(dynamic(move || toolbar_icon(if copied.get() {
                                            "M20 6 9 17l-5-5"
                                        } else {
                                            "M4 17l6-6-6-6 M12 19h8"
                                        })))
                                        .style_with(|style| {
                                            style
                                                .h(px(32.0))
                                                .px(px(10.0))
                                                .gap(px(4.0))
                                                .font_family(GEIST)
                                                .bg(AdaptiveColor::rgb(0xffffff, 0x151515))
                                                .text_color(AdaptiveColor::rgb(0x000000, 0xffffff))
                                                .border_color(border())
                                        })
                                        .on_press(
                                            move || {
                                                let copy = set_clipboard_text(format!(
                                                    "npx shadcn add {}",
                                                    block.id
                                                ));
                                                spawn(async move {
                                                    copied
                                                        .set(copy.await != ClipboardWrite::Failed);
                                                });
                                            },
                                        ),
                                    )
                                    .child(separator().mx_1())
                                    .child(open_in_v0(block.v0)),
                            ),
                    )
                    .child(when(move || show_code.get(), move || {
                        code_viewer::panel(
                            block.id,
                            block.registry,
                            selected_file,
                            preview_height,
                        )
                    }))
                    .child(when(move || !show_code.get(), move || {
                        view()
                            .style_with(frame_style)
                            .justify_center()
                            .items_center()
                            .h(px(preview_height + FRAME_BORDER * 2.0))
                            .child(
                                view()
                                    .items_center()
                                    .justify_center()
                                    .w(move || px(preview_width(size)))
                                    .h_full()
                                    .test_id("blocks-preview-surface")
                                    .child(each(
                                        move || vec![preview_generation.get()],
                                        |generation| *generation,
                                        move |_, _| live_preview(block, size),
                                    )),
                            )
                    }))
            },
        ))
}

fn live_preview(block: Block, size: Signal<Option<f32>>) -> View {
    if let Some(example) = auth_card::AuthExample::from_id(block.id) {
        example.preview(move || preview_width(size)).h_full()
    } else if block.id == "dashboard-01" {
        dashboard::preview(move || preview_width(size))
    } else if block.id == "sidebar-13" {
        settings_dialog::preview(move || preview_width(size), || 930.0)
    } else if block.id == "sidebar-09" {
        sidebar::inbox::preview(move || preview_width(size), || 930.0)
    } else if let Some(layout) = sidebar::projects::Layout::from_id(block.id) {
        sidebar::projects::preview(layout, move || preview_width(size), || 930.0)
    } else if let Some(layout) = sidebar::Layout::from_id(block.id) {
        sidebar::preview(layout, size)
    } else {
        view().w_full().h_full().child(
            image(move || {
                ImageSrc::from(if dark() {
                    block.dark_image
                } else {
                    block.light_image
                })
            })
            .w_full()
            .h(move || px(preview_width(size) * 0.625))
            .role(AccessibilityRole::Image)
            .label(block.description),
        )
    }
}
