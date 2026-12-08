mod auth_card;
mod dashboard;
mod sidebar;

use components::{
    button::{Button, ButtonSize, ButtonVariant, button as empty_button},
    input::input,
};

use nsh_core::{
    AccessibilityCurrent, AutoFill, Checked, RevealOptions, ScrollAlignment, SvgPaint,
    canvas::{LineCap, LineJoin},
    element::{ClipboardWrite, ImageSrc, StyleRefinement, app_url, set_clipboard},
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

fn surface_width() -> f32 {
    (window().width.0 - if narrow() { 48.0 } else { 104.0 }).clamp(0.0, 1336.0)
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
            let style = style.text_size(px(14.0));
            match variant {
                ButtonVariant::Default => style
                    .bg(AdaptiveColor::new(rgb(0x080808), rgb(0xfafafa)))
                    .text_color(AdaptiveColor::new(rgb(0xfafafa), rgb(0x080808))),
                ButtonVariant::Secondary => style.bg(secondary()).text_color(foreground()),
                _ => style.text_color(foreground()),
            }
        })
}

pub(crate) fn page(
    category: impl Fn() -> Category + Copy + 'static,
    select: impl Fn(Category) + Copy + 'static,
    open_relay: impl Fn() + Copy + 'static,
    open_docs: impl Fn() + Copy + 'static,
    toggle_theme: impl Fn() + Copy + 'static,
    open_create: impl Fn() + Copy + 'static,
) -> View {
    let preview = signal(None);
    spawn(async move {
        if let Some(address) = app_url().await
            && let Ok(url) = url::Url::parse(&address)
        {
            preview.set(url.query_pairs().find_map(|(name, value)| {
                match (name.as_ref(), value.as_ref()) {
                    ("preview", "login-01") => Some(false),
                    ("preview", "signup-01") => Some(true),
                    _ => None,
                }
            }));
        }
    });
    view().flex_1().min_h(px(0.0)).child(dynamic(move || {
        if let Some(signup) = preview.get() {
            return scroll()
                .flex_1()
                .min_h(px(0.0))
                .scrollbar(false)
                .child(
                    auth_card::preview(signup, || window().width.0)
                        .min_h(|| window().height)
                        .test_id("blocks-auth-fixture"),
                )
                .into_element();
        }
        gallery(
            category,
            select,
            open_relay,
            open_docs,
            toggle_theme,
            open_create,
        )
        .into_element()
    }))
}

fn gallery(
    category: impl Fn() -> Category + Copy + 'static,
    select: impl Fn(Category) + Copy + 'static,
    open_relay: impl Fn() + Copy + 'static,
    open_docs: impl Fn() + Copy + 'static,
    toggle_theme: impl Fn() + Copy + 'static,
    open_create: impl Fn() + Copy + 'static,
) -> View {
    let gallery_scroll = element_ref();
    let categories = element_ref();

    view()
        .test_id("blocks-gallery")
        .flex_1()
        .min_h(px(0.0))
        .bg(background())
        .text_color(foreground())
        .child(header(
            select,
            open_relay,
            open_docs,
            toggle_theme,
            open_create,
        ))
        .child(
            scroll()
                .element_ref(&gallery_scroll)
                .flex_1()
                .min_h(px(0.0))
                .child(
                    view()
                        .items_center()
                        .w_full()
                        .child(hero(categories, open_docs))
                        .child(
                            view()
                                .w(|| px(surface_width()))
                                .pr(|| {
                                    px(if narrow() {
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
                                        .gap(|| px(if narrow() { 48.0 } else { 102.0 }));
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
                                    px(if !narrow() && category() != Category::Featured {
                                        46.0
                                    } else {
                                        0.0
                                    })
                                })
                                .child(when(
                                    move || category() == Category::Featured,
                                    move || {
                                        view()
                                            .w_full()
                                            .items_center()
                                            .style_when(narrow, |row| {
                                                row.mt(px(48.0)).py(px(24.0)).bg(
                                                    AdaptiveColor::new(
                                                        rgb(0xfcfcfc),
                                                        rgb(0x0f0f0f),
                                                    ),
                                                )
                                            })
                                            .style_when(
                                                || !narrow(),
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
                                        .test_id("blocks-relay-footer")
                                        .w_full()
                                        .items_center()
                                        .justify_center()
                                        .h(|| px(if narrow() { 56.0 } else { 96.0 }))
                                        .bg(AdaptiveColor::new(rgb(0xfcfcfc), rgb(0x0f0f0f)))
                                        .child(
                                            button("Relay chat demo", ButtonVariant::Ghost)
                                                .size(ButtonSize::ExtraSmall)
                                                .style_with(|style| {
                                                    style
                                                        .h(px(44.0))
                                                        .font_family(GEIST)
                                                        .text_color(muted())
                                                })
                                                .on_press(open_relay),
                                        ),
                                ),
                        ),
                ),
        )
}

fn header(
    select: impl Fn(Category) + Copy + 'static,
    open_relay: impl Fn() + Copy + 'static,
    open_docs: impl Fn() + Copy + 'static,
    toggle_theme: impl Fn() + Copy + 'static,
    open_create: impl Fn() + Copy + 'static,
) -> View {
    let menu = signal(false);

    view()
        .flex_shrink_0()
        .child(
            view()
                .h(|| px(if narrow() { 56.0 } else { 64.0 }))
                .px(|| px(if narrow() { 16.0 } else { 24.0 }))
                .flex_row()
                .items_center()
                .justify_between()
                .child(when(narrow, move || {
                    button("Menu", ButtonVariant::Ghost)
                        .on_press(move || menu.update(|open| *open = !*open))
                        .accessibility_state(move || AccessibilityState {
                            expanded: Some(menu.get()),
                            ..Default::default()
                        })
                }))
                .child(when(
                    || !narrow(),
                    move || {
                        view()
                            .flex_row()
                            .items_center()
                            .child(button("Home", ButtonVariant::Ghost).on_press(open_docs))
                            .child(button("Docs", ButtonVariant::Ghost).on_press(open_docs))
                            .child(button("Components", ButtonVariant::Ghost).on_press(open_docs))
                            .child(
                                button("Blocks", ButtonVariant::Ghost)
                                    .on_press(move || select(Category::Featured)),
                            )
                            .child(button("Relay", ButtonVariant::Ghost).on_press(open_relay))
                            .child(button("Create", ButtonVariant::Ghost).on_press(open_create))
                    },
                ))
                .child(
                    view()
                        .flex_row()
                        .gap_1()
                        .items_center()
                        .child(
                            button("GitHub", ButtonVariant::Ghost)
                                .href("https://github.com/csdog/nsh-foundation"),
                        )
                        .child(
                            button("◐", ButtonVariant::Ghost)
                                .accessibility_label("Theme")
                                .on_press(toggle_theme),
                        )
                        .child(button("+ New", ButtonVariant::Default).on_press(open_create)),
                ),
        )
        .child(when(
            move || narrow() && menu.get(),
            move || {
                view()
                    .role(AccessibilityRole::Navigation)
                    .label("Documentation")
                    .px_4()
                    .pb_3()
                    .child(button("Components", ButtonVariant::Ghost).on_press(open_docs))
                    .child(button("Blocks", ButtonVariant::Ghost).on_press(move || {
                        menu.set(false);
                        select(Category::Featured);
                    }))
                    .child(button("Relay chat demo", ButtonVariant::Ghost).on_press(open_relay))
                    .child(button("Create", ButtonVariant::Ghost).on_press(open_create))
            },
        ))
}

fn hero(categories: ElementRef, open_docs: impl Fn() + Copy + 'static) -> View {
    view()
        .test_id("blocks-hero")
        .items_center()
        .w_full()
        .px(|| px(if narrow() { 32.0 } else { 24.0 }))
        .min_h(|| px(if narrow() { 298.0 } else { 382.8 }))
        .pt(|| px(if narrow() { 32.0 } else { 80.0 }))
        .pb(|| px(if narrow() { 32.0 } else { 80.0 }))
        .child(
            button("Trace, Code Block and AI Elements →", ButtonVariant::Secondary)
                .size(ButtonSize::ExtraSmall)
                .style_with(|style| style.h(px(22.0)).text_size(px(12.0)))
                .on_press(open_docs),
        )
        .child(
            text("Building Blocks for the Web")
                .mt(|| px(if narrow() { 8.0 } else { 16.0 }))
                .max_w(|| px(if narrow() { 240.0 } else { 768.0 }))
                .role(AccessibilityRole::Header)
                .font_family(GEIST)
                .font_weight(FontWeight::SEMIBOLD)
                .text_center()
                .text_size(|| px(if narrow() { 30.0 } else { 48.0 }))
                .letter_spacing(|| px(if narrow() { -0.75 } else { -2.4 }))
                .line_height(|| px(if narrow() { 36.0 } else { 52.8 })),
        )
        .child(
            text("Clean, modern building blocks. Copy and paste into your apps. Works with all React frameworks. Open Source. Free forever.")
                .mt(|| px(if narrow() { 8.0 } else { 16.0 }))
                .max_w(px(540.0))
                .font_family(GEIST)
                .text_center()
                .text_size(|| px(if narrow() { 16.0 } else { 18.0 }))
                .line_height(|| px(if narrow() { 24.0 } else { 28.0 })),
        )
        .child(
            view()
                .mt(|| px(if narrow() { 16.0 } else { 24.0 }))
                .flex_row()
                .items_center()
                .gap_2()
                .child(
                    button("Browse Blocks", ButtonVariant::Default)
                        .style_with(|style| style.h(px(35.0)).px(px(12.0)))
                        .on_press(move || reveal_categories(categories)),
                )
                .child(
                    button("View Components", ButtonVariant::Secondary)
                        .style_with(|style| style.h(px(35.0)).px(px(12.0)))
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
    let mut row = view()
        .element_ref(&categories)
        .test_id("blocks-categories")
        .role(AccessibilityRole::Navigation)
        .label("Block categories")
        .flex_row()
        .justify_between()
        .items_center()
        .mt(px(12.0))
        .min_h(px(40.0))
        .mb(|| px(if narrow() { 8.0 } else { 68.0 }));

    let mut options = view().flex_row().style_when(narrow, |style| {
        style.flex_1().min_w(px(0.0)).justify_between()
    });
    for item in Category::ALL {
        options = options.child(
            empty_button()
                .variant(ButtonVariant::Ghost)
                .radius(999.0)
                .accessibility_label(item.label())
                .child(
                    text(item.label())
                        .font_family(GEIST)
                        .text_size(px(16.0))
                        .font_weight(FontWeight::MEDIUM)
                        .text_color(move || {
                            if category() == item {
                                foreground()
                            } else {
                                muted()
                            }
                        }),
                )
                .style_with(|style| {
                    style.h(px(28.0)).px(|| {
                        let padding = if narrow() {
                            // Fit eight horizontal insets around the four measured labels.
                            ((surface_width() - 232.0) / 8.0).clamp(2.0, 16.0)
                        } else {
                            16.0
                        };
                        px(padding)
                    })
                })
                .on_press(move || select(item))
                .accessibility_state(move || AccessibilityState {
                    current: (category() == item).then_some(AccessibilityCurrent::Page),
                    ..Default::default()
                }),
        );
    }
    row = row.child(options);
    row.child(when(
        move || !narrow() && category() == Category::Featured,
        move || {
            button("Browse all blocks", ButtonVariant::Secondary).on_press(move || {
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
        .radius(8.0)
        .style_with(move |style| {
            style
                .w(px(62.0))
                .h(px(24.0))
                .font_family(GEIST)
                .text_size(px(12.0))
                .bg(move || {
                    if show_code.get() == code {
                        AdaptiveColor::new(rgb(0xffffff), rgb(0x2f2f2f))
                    } else {
                        AdaptiveColor::new(rgb(0xf5f5f5), rgb(0x262626))
                    }
                })
                .text_color(move || {
                    if show_code.get() == code {
                        foreground()
                    } else {
                        muted()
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
    canvas(
        Painter::new()
            .scale(16.0 / 24.0, 16.0 / 24.0)
            .stroke_style_from_view(SvgPaint::CurrentColor)
            .line_width(2.0)
            .line_cap(LineCap::Round)
            .line_join(LineJoin::Round)
            .stroke_svg(path),
    )
    .size(px(16.0))
}

fn example_card(block: Block) -> View {
    let show_code = signal(false);
    let copied = signal(false);
    let size = signal(None::<f32>);
    let preview_height = if block.id == "dashboard-01" {
        1000.0
    } else {
        930.0
    };
    let install = format!("npx shadcn add {}", block.id);

    view()
        .test_id(block.id)
        .gap_2()
        .child(when(narrow, move || {
            view()
                .gap_2()
                .child(
                    view()
                        .px_2()
                        .flex_row()
                        .justify_between()
                        .gap_2()
                        .child(
                            text(block.description)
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
                        .child(when(
                            move || !block.id.starts_with("signup-"),
                            move || {
                                image(move || {
                                    ImageSrc::from(if dark() {
                                        block.dark_image
                                    } else {
                                        block.light_image
                                    })
                                })
                                .w_full()
                                .h_full()
                                .accessibility_elements_hidden(true)
                            },
                        )),
                )
        }))
        .child(when(
            || !narrow(),
            move || {
                let install = install.clone();
                let mut devices = view()
                    .test_id("blocks-preview-widths")
                    .flex_row()
                    .items_center()
                    .p(px(1.0))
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
                                style.w(px(28.0)).h(px(28.0)).text_color(foreground()).bg(move || {
                                    if selected() { secondary() } else { AdaptiveColor::TRANSPARENT }
                                })
                            })
                            .on_press(move || size.set(width))
                            .accessibility_state(move || AccessibilityState {
                                pressed: Some(if selected() { Checked::True } else { Checked::False }),
                                ..Default::default()
                            }),
                    );
                }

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
                            .gap_3()
                            .px_2()
                            .child(
                                view()
                                    .flex_row()
                                    .items_center()
                                    .gap_4()
                                    .min_w(px(0.0))
                                    .child(
                                        view()
                                            .flex_row()
                                            .flex_shrink_0()
                                            .p_1()
                                            .rounded(px(12.0))
                                            .bg(AdaptiveColor::new(rgb(0xf5f5f5), rgb(0x262626)))
                                            .child(preview_tab("Preview", false, show_code))
                                            .child(preview_tab("Code", true, show_code)),
                                    )
                                    .child(
                                        view().w(px(1.0)).h(px(16.0)).flex_shrink_0().bg(border()),
                                    )
                                    .child(
                                        text(block.description)
                                            .font_family(GEIST)
                                            .font_weight(FontWeight::MEDIUM)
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
                                    .child(devices)
                                    .child(view().w(px(1.0)).h(px(16.0)).flex_shrink_0().bg(border()))
                                    .child(
                                        Button::new(move || {
                                            SharedString::from(if copied.get() {
                                                "Copied".to_owned()
                                            } else {
                                                install.clone()
                                            })
                                        })
                                        .variant(ButtonVariant::Outline)
                                        .radius(8.0)
                                        .icon_start(toolbar_icon("M4 17l6-6-6-6 M12 19h8"))
                                        .style_with(|style| style.h(px(32.0)).px(px(10.0)).font_family(GEIST).border_color(border()))
                                        .on_press(
                                            move || {
                                                let copy = set_clipboard(format!(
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
                                    .child(view().w(px(1.0)).h(px(16.0)).flex_shrink_0().bg(border()))
                                    .child(
                                        button("Open preview", ButtonVariant::Default)
                                            .radius(8.0)
                                            .style_with(|style| style.h(px(30.0)).px(px(9.0)).font_family(GEIST))
                                            .href(block.upstream),
                                    ),
                            ),
                    )
                    .child(
                        view()
                            .style_with(frame_style)
                            .justify_center()
                            .items_center()
                            .h(px(preview_height + FRAME_BORDER * 2.0))
                            .child(when(
                                move || show_code.get(),
                                move || {
                                    view()
                                        .items_center()
                                        .gap_3()
                                        .child(
                                            text(format!("npx shadcn add {}", block.id))
                                                .font_family("monospace"),
                                        )
                                        .child(
                                            button("View registry source", ButtonVariant::Outline)
                                                .href(block.registry),
                                        )
                                },
                            ))
                            .child(when(
                                move || !show_code.get(),
                                move || {
                                    view()
                                        .items_center()
                                        .justify_center()
                                        .w(move || px(preview_width(size)))
                                        .h_full()
                                        .test_id("blocks-preview-surface")
                                        .child(live_preview(block, size))
                                },
                            )),
                    )
            },
        ))
}

fn live_preview(block: Block, size: Signal<Option<f32>>) -> View {
    if matches!(block.id, "login-01" | "signup-01") {
        auth_card::preview(block.id == "signup-01", move || preview_width(size)).h_full()
    } else if block.id.starts_with("login-") || block.id.starts_with("signup-") {
        auth_preview(block, size)
    } else if block.id == "dashboard-01" {
        dashboard::preview(size)
    } else if matches!(block.id, "sidebar-03" | "sidebar-07") {
        sidebar::preview(block.id == "sidebar-07", size)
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

fn auth_preview(block: Block, size: Signal<Option<f32>>) -> View {
    let signup = block.id.starts_with("signup-");
    let only_email = block.id == "login-05";
    let split = block.id.ends_with("-02") || block.id.ends_with("-04");
    let muted_backdrop = block.id.ends_with("-03");
    let email = signal(String::new());
    let name = signal(String::new());
    let password = signal(String::new());
    let confirm = signal(String::new());
    let status = signal("");
    let valid = move || {
        email.with(|value| value.trim().contains('@'))
            && (only_email || password.with(|value| !value.is_empty()))
            && (!signup
                || (name.with(|value| !value.trim().is_empty()) && password.get() == confirm.get()))
    };
    let submit = move || {
        if valid() {
            password.set(String::new());
            confirm.set(String::new());
            status.set("Demo complete. No credentials were sent.");
        }
    };
    let form = view()
        .w_full()
        .max_w(px(350.0))
        .px_4()
        .gap_4()
        .child(
            view()
                .gap_1()
                .child(
                    text(if signup {
                        "Create your account"
                    } else {
                        "Login to your account"
                    })
                    .text_xl()
                    .font_weight(FontWeight::SEMIBOLD),
                )
                .child(
                    text(if signup {
                        "Enter your information below to create your account"
                    } else {
                        "Enter your email below to login to your account"
                    })
                    .text_sm()
                    .text_color(muted()),
                ),
        )
        .child(signup.then(|| auth_input("Full Name", "John Doe", name, false)))
        .child(auth_input("Email", "m@example.com", email, false))
        .child((!only_email).then(|| auth_input("Password", "", password, true)))
        .child(signup.then(|| auth_input("Confirm Password", "", confirm, true)))
        .child(
            button(
                if signup { "Create Account" } else { "Login" },
                ButtonVariant::Default,
            )
            .radius(8.0)
            .disabled(move || !valid())
            .on_press(submit),
        )
        .child(
            button(
                if signup {
                    "Sign up with GitHub"
                } else {
                    "Login with GitHub"
                },
                ButtonVariant::Outline,
            )
            .radius(8.0)
            .on_press(move || status.set("This preview does not connect to GitHub.")),
        )
        .child(when(
            move || !status.get().is_empty(),
            move || text(move || status.get()).text_sm(),
        ));

    view()
        .w_full()
        .h_full()
        .flex_row()
        .items_center()
        .bg(if muted_backdrop {
            secondary()
        } else {
            background()
        })
        .child(view().flex_1().items_center().justify_center().child(form))
        .child(when(
            move || split && preview_width(size) >= 768.0,
            || {
                view()
                    .flex_1()
                    .h_full()
                    .items_center()
                    .justify_center()
                    .bg(secondary())
                    .child(text("◯").text_size(px(48.0)).text_color(muted()))
            },
        ))
}

fn auth_input(
    label: &'static str,
    placeholder: &'static str,
    value: Signal<String>,
    masked: bool,
) -> View {
    view()
        .gap_2()
        .child(text(label).text_sm().font_weight(FontWeight::MEDIUM))
        .child(
            input()
                .masked(masked)
                .auto_fill(AutoFill::Off)
                .auto_correct(false)
                .auto_capitalize(AutoCapitalize::None)
                .label(label)
                .placeholder(placeholder)
                .value(value)
                .on_change(move |next: &str| value.set(next.into()))
                .style_with(|style| {
                    style
                        .h(px(36.0))
                        .rounded(px(8.0))
                        .bg(background())
                        .border_color(border())
                }),
        )
}
