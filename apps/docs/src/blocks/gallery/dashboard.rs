//! Native dashboard using the sample figures and records from shadcn/ui's
//! New York v4 Dashboard block, distributed under the MIT license.
//! https://ui.shadcn.com/r/styles/new-york-v4/dashboard-01.json

use std::{collections::BTreeMap, sync::LazyLock, time::Duration};

use components::{
    button::{ButtonSize, ButtonVariant, button as empty_button},
    button_group::ButtonGroup,
    chart::{ChartSeries, ChartTooltipContent, ChartTooltipRow, LineInterpolation},
    checkbox::Checkbox,
    data_table::{DataTable, DataTableColumn, DataTablePagination, DataTableParts},
    dropdown_menu::{
        DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger,
        dropdown_menu_separator,
    },
    select::{Select, SelectContent, SelectItem, SelectTrigger, SelectValue},
    toast::{Toast, ToastKind, Toaster},
};
use nsh_base::{
    plot::{
        AreaY0, AxisLabelStyle, AxisPlacement, Curve, PlotAccessibilityValue, Scale, TickFormat,
        TooltipPlacement, area, grid, plot, plot_axis,
    },
    tab, tabs,
};
use nsh_core::{
    Checked, SvgPaint,
    element::{RowAccessor, Rows, Style, StyleRefinement, input, reactive::Owner},
    geometry::Axis,
    keymap::Keystroke,
    platform::Os,
    prelude::*,
};
use serde_json::Value;

use super::{GEIST, background, block_icon, border, button, foreground, muted, secondary};
use crate::examples::toggle_examples::icon;

#[path = "dashboard_reviewer.rs"]
mod reviewer_popup;

const PANELS: [(&str, &str, &str, &str, &str); 4] = [
    (
        "Total Revenue",
        "$1,250.00",
        "+12.5%",
        "Trending up this month",
        "Visitors for the last 6 months",
    ),
    (
        "New Customers",
        "1,234",
        "-20%",
        "Down 20% this period",
        "Acquisition needs attention",
    ),
    (
        "Active Accounts",
        "45,678",
        "+12.5%",
        "Strong user retention",
        "Engagement exceed targets",
    ),
    (
        "Growth Rate",
        "4.5%",
        "+4.5%",
        "Steady performance increase",
        "Meets growth projections",
    ),
];
const VISITORS: [(&str, f64, f64); 91] = include!("dashboard_visitors.in");
static RECORDS: LazyLock<Vec<Value>> = LazyLock::new(|| {
    serde_json::from_str(include_str!("dashboard_rows.json")).expect("bundled dashboard records")
});

const LOGO: &str = "M14 8a6 6 0 1 1-12 0 6 6 0 0 1 12 0ZM4 5c2-2 6-2 8 0";
const SIDEBAR: &str = "M3 3h10v10H3ZM6.5 3v10";
const HOME: &str = "M3 10a5 5 0 0 1 10 0v2H3Zm5 0 2.7-3";
const LIST: &str = "M6 4h7M6 8h7M6 12h7M3 4h1M3 8h1M3 12h1";
const CHART: &str = "M3 12h10M4 11V7m4 4V4m4 7V6";
const FOLDER: &str = "M2.5 5h4L8 6.5h5.5v6H2.5Z";
const PEOPLE: &str = "M8 7a2 2 0 1 0 0-4 2 2 0 0 0 0 4Zm-4 6v-1a4 4 0 0 1 8 0v1M13 7a2 2 0 0 0 0-4m.5 6c1 .5 1.5 1.5 1.5 3";
const DATABASE: &str = "M12.5 4.5c0 1.1-2 2-4.5 2s-4.5-.9-4.5-2 2-2 4.5-2 4.5.9 4.5 2ZM3.5 4.5v7c0 1.1 2 2 4.5 2s4.5-.9 4.5-2v-7M3.5 8c0 1.1 2 2 4.5 2s4.5-.9 4.5-2";
const FILE: &str = "M4 2.5h5l3 3v8H4Zm5 0v3h3M6 8h4m-4 2.5h4";
const SEARCH: &str = "M10.5 10.5l3 3m-2-6a4 4 0 1 1-8 0 4 4 0 0 1 8 0Z";
const MORE: &str = "M3 8h1m3.5 0h1m3.5 0h1";
const ROW_MORE: &str = "M8 3.5v.1m0 4.35v.1m0 4.35v.1";
const PLUS: &str = "M3 8h10M8 3v10";
const MAIL: &str = "M2.5 4.5h11v7h-11Zm0 .5L8 9l5.5-4";
const GEAR: &str = "M8 3v1m0 8v1M3 8h1m8 0h1M4.4 4.4l.7.7m5.8 5.8.7.7m0-7.2-.7.7m-5.8 5.8-.7.7M11 8a3 3 0 1 1-6 0 3 3 0 0 1 6 0Z";
const HELP: &str =
    "M14 8a6 6 0 1 1-12 0 6 6 0 0 1 12 0ZM6.5 6a1.5 1.5 0 1 1 2.2 1.3C8 7.7 8 8 8 9m0 2v.2";
const TREND_UP: &str = "M3 17l6-6 4 4 8-8M14 7h7v7";
const TREND_DOWN: &str = "M3 7l6 6 4-4 8 8M14 17h7v-7";

fn sidebar_tint() -> AdaptiveColor {
    AdaptiveColor::new(rgb(0xfafafa), rgb(0x171717))
}

fn paper() -> AdaptiveColor {
    AdaptiveColor::new(rgb(0xffffff), rgb(0x171717))
}

fn card_style(style: StyleRefinement) -> StyleRefinement {
    style
        .bg(paper())
        .rounded(px(16.0))
        .border(px(1.0))
        .border_color(border())
}

fn heading(value: &'static str) -> Text {
    text(value)
        .font_family(GEIST)
        .text_base()
        .font_weight(FontWeight::SEMIBOLD)
}

#[derive(Clone, Copy)]
struct Dashboard {
    desktop_open: Signal<bool>,
    compact_open: Signal<bool>,
    section: Signal<&'static str>,
    days: Signal<Option<usize>>,
    added: Signal<usize>,
    document_edits: Stored<BTreeMap<(i64, &'static str), SharedString>>,
    toaster: Toaster,
}

pub(super) fn preview(width: impl Fn() -> f32 + Copy + 'static) -> View {
    let state = Dashboard {
        desktop_open: signal(true),
        compact_open: signal(false),
        section: signal("Documents"),
        days: signal(None),
        added: signal(0),
        document_edits: stored(BTreeMap::new()),
        toaster: Toaster::new(),
    };
    let wide = move || width() >= 768.0;
    let padding = move || if width() >= 1024.0 { 24.0 } else { 16.0 };
    let days = move || state.days.get().unwrap_or(if wide() { 91 } else { 8 });
    let side = move || {
        if wide() {
            state.desktop_open.get()
        } else {
            state.compact_open.get()
        }
    };
    let content_width = move || {
        let inset = if wide() {
            if side() { 296.0 } else { 16.0 }
        } else {
            0.0
        };
        (width() - inset).max(0.0)
    };
    view()
        .test_id("blocks-native-dashboard")
        .w_full()
        .h_full()
        .relative()
        .flex_row()
        .style_when(wide, |style| style.pr(px(8.0)).py(px(8.0)))
        .bg(sidebar_tint())
        .text_color(foreground())
        .child(when(move || wide() && side(), move || sidebar(state)))
        .child(
            view()
                .style_when(move || wide() && !side(), |style| style.ml(px(8.0)))
                .flex_1()
                .min_w(px(0.0))
                .h_full()
                .style_when(wide, |style| style.rounded(px(16.0)))
                .bg(background())
                .overflow_hidden()
                .child(
                    view()
                        .h(px(48.0))
                        .flex_shrink_0()
                        .flex_row()
                        .items_center()
                        .gap(move || px(if width() >= 1024.0 { 8.0 } else { 4.0 }))
                        .px(move || px(padding()))
                        .border_b(px(1.0))
                        .border_color(border())
                        .child(
                            button("", ButtonVariant::Ghost)
                                .size(ButtonSize::IconSmall)
                                .radius(8.0)
                                .style_with(|style| style.ml(px(-4.0)))
                                .icon_start(icon(SIDEBAR, false))
                                .accessibility_label("Toggle dashboard sidebar")
                                .on_press(move || {
                                    if wide() {
                                        state.desktop_open.update(|open| *open = !*open);
                                    } else {
                                        state.compact_open.update(|open| *open = !*open);
                                    }
                                })
                                .accessibility_state(move || AccessibilityState {
                                    expanded: Some(side()),
                                    ..Default::default()
                                }),
                        )
                        .child(view().w(px(1.0)).h(px(16.0)).mx_2().bg(border()))
                        .child(
                            text(move || state.section.get())
                                .test_id("blocks-dashboard-current-section")
                                .font_family(GEIST)
                                .text_base()
                                .font_weight(FontWeight::MEDIUM),
                        )
                        .child(view().flex_1())
                        .child(when(
                            move || width() >= 640.0,
                            || button("GitHub", ButtonVariant::Ghost)
                                .size(ButtonSize::Small)
                                .radius(8.0)
                                .href("https://github.com/shadcn-ui/ui/tree/main/apps/v4/app/(examples)/dashboard"),
                        )),
                )
                .child(
                    scroll()
                        .w_full()
                        .min_h(px(0.0))
                        .flex_1()
                        .scrollbar(false)
                        .child(
                            view()
                                .gap(move || px(if wide() { 24.0 } else { 16.0 }))
                                .px(move || px(padding()))
                                .py(move || px(if wide() { 24.0 } else { 16.0 }))
                                .child(statistics(content_width, padding))
                                .child(visitors(
                                    state,
                                    days,
                                    move || (content_width() - 2.0 * padding()).max(0.0),
                                    move || width() < 640.0,
                                ))
                                .child(documents(state, content_width, move || width() >= 1024.0)),
                        ),
                ),
        )
        .child(when(move || !wide() && side(), move || {
            view()
                .absolute()
                .left(px(0.0))
                .top(px(0.0))
                .bottom(px(0.0))
                .bg(sidebar_tint())
                .border_r(px(1.0))
                .border_color(border())
                .child(
                    button("Close sidebar", ButtonVariant::Ghost)
                        .on_press(move || state.compact_open.set(false)),
                )
                .child(sidebar(state).flex_1())
        }))
        .child(state.toaster.viewport())
}

fn sidebar(state: Dashboard) -> View {
    view()
        .role(AccessibilityRole::Navigation)
        .label("Dashboard sidebar")
        .w(px(288.0))
        .flex_shrink_0()
        .h_full()
        .p_3()
        .gap_4()
        .child(
            view()
                .flex_row()
                .items_center()
                .gap_2()
                .px_3()
                .h(px(30.0))
                .child(icon(LOGO, false))
                .child(heading("Acme Inc.")),
        )
        .child(
            view()
                .flex_row()
                .gap_2()
                .child(
                    button("Quick Create", ButtonVariant::Default)
                        .radius(8.0)
                        .icon_start(icon(PLUS, false))
                        .style_with(|style| style.flex_1().justify_start())
                        .on_press(move || state.added.update(|amount| *amount += 1)),
                )
                .child(
                    button("", ButtonVariant::Outline)
                        .size(ButtonSize::Icon)
                        .radius(8.0)
                        .icon_start(icon(MAIL, false))
                        .accessibility_label("Inbox")
                        .on_press(move || state.section.set("Inbox")),
                ),
        )
        .child(
            view().gap_1().children(
                [
                    ("Dashboard", HOME),
                    ("Lifecycle", LIST),
                    ("Analytics", CHART),
                    ("Projects", FOLDER),
                    ("Team", PEOPLE),
                ]
                .into_iter()
                .map(|(name, path)| nav_action(state, name, path)),
            ),
        )
        .child(
            view()
                .gap_1()
                .pt_3()
                .child(
                    text("Documents")
                        .font_family(GEIST)
                        .text_xs()
                        .text_color(muted())
                        .px_3(),
                )
                .children(
                    [
                        ("Data Library", DATABASE),
                        ("Reports", FILE),
                        ("Word Assistant", FILE),
                        ("More", MORE),
                    ]
                    .into_iter()
                    .map(|(name, path)| nav_action(state, name, path)),
                ),
        )
        .child(view().flex_1())
        .child(
            view().gap_1().children(
                [("Settings", GEAR), ("Get Help", HELP), ("Search", SEARCH)]
                    .into_iter()
                    .map(|(name, path)| nav_action(state, name, path)),
            ),
        )
        .child(
            view()
                .h(px(47.0))
                .px_3()
                .flex_row()
                .items_center()
                .gap_2()
                .child(
                    image(nsh_core::element::ImageSrc::from(
                        "asset:/@docs/avatar-shadcn.jpg",
                    ))
                    .size(px(32.0))
                    .rounded(px(8.0))
                    .accessibility_elements_hidden(true),
                )
                .child(
                    view()
                        .child(text("shadcn").font_family(GEIST).text_sm())
                        .child(
                            text("m@example.com")
                                .font_family(GEIST)
                                .text_xs()
                                .text_color(muted()),
                        ),
                ),
        )
}

fn nav_action(state: Dashboard, name: &'static str, path: &'static str) -> View {
    button(name, ButtonVariant::Ghost)
        .size(ButtonSize::Small)
        .radius(8.0)
        .icon_start(icon(path, false))
        .style_with(move |style| {
            style.justify_start().bg(move || {
                if state.section.get() == name {
                    secondary()
                } else {
                    AdaptiveColor::TRANSPARENT
                }
            })
        })
        .on_press(move || state.section.set(name))
}

fn statistics(
    content_width: impl Fn() -> f32 + Copy + 'static,
    padding: impl Fn() -> f32 + Copy + 'static,
) -> View {
    let columns = move || match content_width() {
        width if width >= 1024.0 => 4.0,
        width if width >= 576.0 => 2.0,
        _ => 1.0,
    };
    let card_width = move || {
        let columns = columns();
        ((content_width() - 2.0 * padding() - (columns - 1.0) * 16.0) / columns).max(0.0)
    };
    view()
        .flex_row()
        .flex_wrap()
        .items_stretch()
        .gap(px(16.0))
        .children(PANELS.map(|(label, number, trend, note, caption)| {
            let trend_icon = if trend.starts_with('-') {
                TREND_DOWN
            } else {
                TREND_UP
            };
            view()
                .style_with(card_style)
                .rounded(px(14.0))
                .border_color(AdaptiveColor::new(
                    rgb(0xe5e5e5),
                    rgb(0xffffff).opacity(0.1),
                ))
                .shadow_xs()
                .bg_linear_to_t()
                .gradient_from(AdaptiveColor::rgb(0x000000, 0xe5e5e5).opacity(0.05))
                .gradient_to(paper())
                .w(move || px(card_width()))
                .p(px(24.0))
                .gap(px(24.0))
                .child(
                    view()
                        .flex_row()
                        .items_start()
                        .justify_between()
                        .gap_2()
                        .child(
                            view()
                                .items_start()
                                .flex_shrink_0()
                                .gap_2()
                                .child(text(label).font_family(GEIST).text_sm().text_color(muted()))
                                .child(
                                    text(number)
                                        .font_family(GEIST)
                                        .tabular_nums()
                                        .text_size(move || {
                                            px(if card_width() >= 252.0 { 30.0 } else { 24.0 })
                                        })
                                        .line_height(move || {
                                            px(if card_width() >= 252.0 { 36.0 } else { 32.0 })
                                        })
                                        .font_weight(FontWeight::SEMIBOLD),
                                ),
                        )
                        .child(
                            view()
                                .h(px(22.0))
                                .flex_row()
                                .items_center()
                                .gap(px(4.0))
                                .border(px(1.0))
                                .border_color(border())
                                .rounded_full()
                                .px_2()
                                .flex_shrink_0()
                                .child(
                                    block_icon(trend_icon, 12.0)
                                        .accessibility_elements_hidden(true),
                                )
                                .child(
                                    text(trend)
                                        .font_family(GEIST)
                                        .text_xs()
                                        .font_weight(FontWeight::MEDIUM),
                                ),
                        ),
                )
                .child(
                    view()
                        .gap(px(6.0))
                        .child(
                            view()
                                .flex_row()
                                .items_start()
                                .gap_2()
                                .child(
                                    text(note)
                                        .min_w(px(0.0))
                                        .flex_shrink(1.0)
                                        .font_family(GEIST)
                                        .text_sm()
                                        .font_weight(FontWeight::MEDIUM),
                                )
                                .child(
                                    block_icon(trend_icon, 16.0)
                                        .flex_shrink_0()
                                        .accessibility_elements_hidden(true),
                                ),
                        )
                        .child(
                            text(caption)
                                .font_family(GEIST)
                                .text_sm()
                                .text_color(muted()),
                        ),
                )
        }))
}

fn visitors(
    state: Dashboard,
    days: impl Fn() -> usize + Copy + 'static,
    card_width: impl Fn() -> f32 + Copy + 'static,
    phone: impl Fn() -> bool + Copy + 'static,
) -> View {
    let periods = [
        ("Last 3 months", 91),
        ("Last 30 days", 31),
        ("Last 7 days", 8),
    ];
    let compact = move || card_width() < 767.0;
    view()
        .test_id("blocks-dashboard-visitors")
        .style_with(card_style)
        .min_h(move || px(if phone() { 384.0 } else { 392.0 }))
        .py(px(24.0))
        .gap(move || px(if phone() { 45.0 } else { 53.0 }))
        .child(
            view()
                .px(px(24.0))
                .flex_row()
                .flex_wrap()
                .justify_between()
                .gap_2()
                .child(
                    view()
                        .gap_2()
                        .child(
                            heading("Total Visitors")
                                .line_height(px(16.0))
                                .translate_y(px(-1.0)),
                        )
                        .child(
                            text(move || {
                                if card_width() < 540.0 {
                                    "Last 3 months"
                                } else {
                                    "Total for the last 3 months"
                                }
                            })
                            .font_family(GEIST)
                            .text_sm()
                            .text_color(muted()),
                        ),
                )
                .child(when(compact, move || {
                    let active_days = computed(days);
                    let selected = signal(Some(active_days.get_untracked().to_string().into()));
                    effect(move || {
                        selected.set(Some(active_days.get().to_string().into()));
                    });
                    let items = periods
                        .into_iter()
                        .fold(SelectContent::new(), |items, (label, span)| {
                            items.item(SelectItem::new(span.to_string(), label))
                        });
                    let trigger = view()
                        .test_id("select-trigger")
                        .w_full()
                        .h(px(32.0))
                        .px(px(12.0))
                        .flex_row()
                        .items_center()
                        .justify_between()
                        .gap_2()
                        .rounded(px(8.0))
                        .border(px(1.0))
                        .border_color(AdaptiveColor::rgb(0xe5e5e5, 0x424242))
                        .bg(AdaptiveColor::rgb(0xffffff, 0x212121))
                        .shadow_xs()
                        .focus_visible(|style| {
                            let ring = nsh_base::theme().ring;
                            style
                                .border_color(ring)
                                .ring(px(3.0))
                                .ring_color(ring.opacity(0.3))
                        })
                        .child(
                            text(move || {
                                periods
                                    .iter()
                                    .find(|(_, span)| *span == days())
                                    .map_or(periods[0].0, |(label, _)| *label)
                            })
                            .min_w(px(0.0))
                            .truncate()
                            .font_family(GEIST)
                            .text_sm()
                            .text_color(AdaptiveColor::rgb(0x000000, 0xfafafa)),
                        )
                        .child(
                            icon("m4 6 4 4 4-4", false)
                                .flex_shrink_0()
                                .text_color(muted())
                                .accessibility_elements_hidden(true),
                        );
                    view().w(px(160.0)).child(
                        Select::new(
                            "Visitor period",
                            SelectTrigger::new(SelectValue::new("Last 3 months")).surface(trigger),
                            items,
                        )
                        .value(selected)
                        .on_change(move |value| {
                            if let Some(span) = value
                                .and_then(|value| value.parse::<usize>().ok())
                                .filter(|span| periods.iter().any(|(_, days)| days == span))
                            {
                                state.days.set(Some(span));
                            }
                        }),
                    )
                }))
                .child(when(
                    move || !compact(),
                    move || {
                        periods.into_iter().fold(
                            ButtonGroup::new("Visitor period"),
                            |group, (label, span)| {
                                group.child(
                                    button(label, ButtonVariant::Outline)
                                        .radius(8.0)
                                        .style_with(move |style| {
                                            style
                                                .h(px(36.0))
                                                .px(px(16.0))
                                                .font_family(GEIST)
                                                .bg(move || {
                                                    if days() == span {
                                                        AdaptiveColor::rgb(0xf5f5f5, 0x404040)
                                                    } else {
                                                        paper()
                                                    }
                                                })
                                                .border_color(move || {
                                                    if days() == span {
                                                        AdaptiveColor::rgb(0xe5e5e5, 0x5c5c5c)
                                                    } else {
                                                        AdaptiveColor::rgb(0xe5e5e5, 0x3a3a3a)
                                                    }
                                                })
                                        })
                                        .on_press(move || state.days.set(Some(span)))
                                        .accessibility_state(move || AccessibilityState {
                                            pressed: Some(if days() == span {
                                                Checked::True
                                            } else {
                                                Checked::False
                                            }),
                                            ..Default::default()
                                        }),
                                )
                            },
                        )
                    },
                )),
        )
        .child(
            view()
                .px(move || px(if phone() { 13.0 } else { 29.0 }))
                .pb(move || px(if phone() { 35.0 } else { 34.0 }))
                .child(dynamic(move || visitor_chart(days(), card_width()))),
        )
}

fn visitor_chart(days: usize, width: f32) -> impl IntoElement {
    let samples = &VISITORS[VISITORS.len() - days..];
    let hovered = signal(None::<u32>);
    let tone = AdaptiveColor::rgb(0x000000, 0xe5e5e5);
    let displayed_days = if days == 91 && width >= 900.0 {
        (4..=81).step_by(7).collect::<Vec<_>>()
    } else if days == 8 {
        let step = if width < 640.0 { 2 } else { 1 };
        (1..days - 1).step_by(step).collect()
    } else {
        let groups = if width < 640.0 { 4 } else { 12 };
        let step = days.div_ceil(groups);
        (0..days - 1).step_by(step).collect()
    };
    let ticks = displayed_days
        .into_iter()
        .chain(std::iter::once(days - 1))
        .map(|day| day as f64)
        .collect();
    let plot_data = Rows::from_columns(
        days,
        [
            ("mobile".into(), samples.iter().map(|row| row.2).collect()),
            ("desktop".into(), samples.iter().map(|row| row.1).collect()),
        ],
    );
    // Keep the original rows for keyboard and pointer navigation. Only the
    // painted bands use interpolated samples between daily values.
    let bands = [
        (
            0.48,
            LineInterpolation::Natural.band_samples(samples.iter().map(|row| [0.0, row.2])),
        ),
        (
            0.60,
            LineInterpolation::Natural
                .band_samples(samples.iter().map(|row| [row.2, row.1 + row.2])),
        ),
    ]
    .map(|(opacity, band)| {
        area()
            .data(band.unwrap_or_default())
            .x(RowAccessor::key("x"))
            .y0(AreaY0::from(RowAccessor::key("lower")))
            .y1(RowAccessor::key("upper"))
            .curve(Curve::Linear)
            .hover_dot_class("hidden")
            .stroke_color(tone)
            .stroke_width(px(1.0))
            .background_style(move |style| {
                style
                    .bg_linear_to_b()
                    .gradient_from(tone.opacity(opacity))
                    .gradient_from_position(percentage(0.05))
                    .gradient_to(tone.opacity(0.06))
                    .gradient_to_position(percentage(0.95))
            })
    });
    plot()
        .w_full()
        .h(px(210.0))
        .data(plot_data)
        .x_scale(Scale::Linear {
            domain: Some([0.0, (days - 1) as f64]),
            reverse: false,
        })
        .y_scale(Scale::Linear {
            domain: Some([0.0, 1200.0]),
            reverse: false,
        })
        .accessibility_label("Total visitors by day")
        .accessibility_value(move || {
            let (date, desktop, mobile) = *samples.get(hovered.get()? as usize)?;
            Some(PlotAccessibilityValue {
                text: Some(format!("{date}, Desktop {desktop}, Mobile {mobile}").into()),
                ..Default::default()
            })
        })
        .on_hover_change(move |row: &Option<u32>| hovered.set(*row))
        .tooltip_placement(TooltipPlacement::Pointer)
        .tooltip_content(dynamic(move || {
            let (date, desktop, mobile) = *samples.get(hovered.get()? as usize)?;
            Some(
                ChartTooltipContent::new(
                    date,
                    vec![
                        ChartTooltipRow::new(ChartSeries::new("desktop", "Desktop", tone), desktop),
                        ChartTooltipRow::new(
                            ChartSeries::new("mobile", "Mobile", tone.opacity(0.65)),
                            mobile,
                        ),
                    ],
                )
                .surface(),
            )
        }))
        .child(
            grid()
                .y(Some(vec![0.0, 300.0, 600.0, 900.0, 1200.0]))
                .stroke_width(px(1.0))
                .stroke_color(AdaptiveColor::new(rgb(0xf1f1f1), rgb(0x202020))),
        )
        .child(
            plot_axis()
                .placement(AxisPlacement::Bottom)
                .tick_values(Some(ticks))
                .format(TickFormat::from_fn(move |value, _| {
                    samples[value as usize].0.into()
                }))
                .label_class("pt-[11px] text-xs")
                .label_style(AxisLabelStyle::from(Style::from(
                    StyleRefinement::default()
                        .font_family(GEIST)
                        .text_color(AdaptiveColor::rgb(0x666666, 0x666666)),
                ))),
        )
        .children(bands)
}

const DOCUMENT_VIEWS: [(&str, &str, &str); 4] = [
    ("outline", "Outline", ""),
    ("past", "Past Performance", "3"),
    ("people", "Key Personnel", "2"),
    ("focus", "Focus Documents", ""),
];
const COLUMNS: &str = "M2 3h12v10H2ZM6 3v10m4-10v10";
const CHEVRON_DOWN: &str = "m4.5 6.5 3.5 3.5 3.5-3.5";

fn documents(
    state: Dashboard,
    content_width: impl Fn() -> f32 + Copy + 'static,
    detailed_pagination: impl Fn() -> bool + Copy + 'static,
) -> View {
    let wide = move || content_width() >= 896.0;
    let selected = signal(Some(SharedString::from("outline")));
    let panels: [ElementRef; 4] = std::array::from_fn(|_| element_ref());
    let add_ref = element_ref();
    let owner = Owner::current();
    view()
        .test_id("blocks-dashboard-documents")
        .font_family(GEIST)
        .child(dynamic(move || {
            let columns = empty_button()
                .variant(ButtonVariant::Outline)
                .size(ButtonSize::Small)
                .radius(8.0)
                .accessibility_label("Customize Columns")
                .icon_start(icon(COLUMNS, false))
                .icon_end(icon(CHEVRON_DOWN, false))
                .style_with(|style| document_outline(style.h(px(32.0))))
                .child(
                    text(move || {
                        if wide() {
                            "Customize Columns"
                        } else {
                            "Columns"
                        }
                    })
                    .font_family(GEIST)
                    .text_sm()
                    .font_weight(FontWeight::MEDIUM),
                )
                .surface();
            let DataTableParts {
                columns,
                table,
                pagination,
                ..
            } = document_table(state)
                .columns_trigger(columns)
                .pagination(move |pager| document_pagination(pager, detailed_pagination))
                .into_parts();
            let outline = move || selected.with(|value| value.as_deref() == Some("outline"));
            let add = empty_button()
                .variant(ButtonVariant::Outline)
                .size(ButtonSize::Small)
                .radius(8.0)
                .accessibility_label("Add Section")
                .icon_start(icon(PLUS, false))
                .style_with(|style| document_outline(style.h(px(32.0))))
                .child(when(wide, || {
                    text("Add Section")
                        .font_family(GEIST)
                        .text_sm()
                        .font_weight(FontWeight::MEDIUM)
                }))
                .on_press(move || {
                    state.added.update(|amount| *amount += 1);
                    owner.run(|| {
                        spawn(async move {
                            next_frame().await;
                            add_ref.focus();
                        });
                    });
                })
                .element_ref(&add_ref);
            view()
                .gap_6()
                .child(
                    view()
                        .test_id("blocks-dashboard-document-toolbar")
                        .flex_row()
                        .items_center()
                        .justify_between()
                        .gap_2()
                        .child(when(wide, move || document_tabs(selected, panels)))
                        .child(when(move || !wide(), move || compact_documents(selected)))
                        .child(
                            view()
                                .flex_row()
                                .flex_shrink_0()
                                .items_center()
                                .gap_2()
                                .child(columns)
                                .child(add),
                        ),
                )
                .child(
                    view()
                        .role(AccessibilityRole::TabPanel)
                        .label("Outline")
                        .element_ref(&panels[0])
                        .accessibility_elements_hidden(move || !outline())
                        .style_when(move || !outline(), |style| style.hidden())
                        .gap_4()
                        .child(table)
                        .child(pagination),
                )
                .children(DOCUMENT_VIEWS.into_iter().enumerate().skip(1).map(
                    |(index, (id, label, _))| {
                        when(
                            move || selected.with(|value| value.as_deref() == Some(id)),
                            move || {
                                view()
                                    .role(AccessibilityRole::TabPanel)
                                    .label(label)
                                    .element_ref(&panels[index])
                                    .child(
                                        view()
                                            .test_id("blocks-dashboard-empty-document-view")
                                            .label("Empty document view")
                                            .w_full()
                                            .aspect_ratio(16.0 / 9.0)
                                            .rounded(px(8.0))
                                            .border(px(1.0))
                                            .border_color(border())
                                            .border_dashed(),
                                    )
                            },
                        )
                    },
                ))
        }))
}

fn document_tabs(
    selected: Signal<Option<SharedString>>,
    panels: [ElementRef; 4],
) -> impl IntoElement {
    tabs()
        .accessibility_label("Document views")
        .orientation(Axis::Horizontal)
        .flex_row()
        .items_center()
        .rounded(px(10.0))
        .bg(secondary())
        .p(px(3.0))
        .h(px(36.0))
        .children(
            DOCUMENT_VIEWS
                .into_iter()
                .enumerate()
                .map(|(index, (id, label, count))| {
                    let active = move || selected.with(|value| value.as_deref() == Some(id));
                    let panel = panels[index];
                    let label_for_accessibility = if count.is_empty() {
                        label.to_owned()
                    } else {
                        format!("{label} {count}")
                    };
                    tab()
                        .accessibility_label(label_for_accessibility)
                        .accessibility_controls(move || active().then_some(panel))
                        .selected(active)
                        .on_press(move || selected.set(Some(id.into())))
                        .flex_row()
                        .items_center()
                        .justify_center()
                        .gap_2()
                        .h(px(30.0))
                        .px_2()
                        .rounded(px(7.0))
                        .text_color(move || if active() { foreground() } else { muted() })
                        .border(px(1.0))
                        .border_color(move || {
                            if active() {
                                AdaptiveColor::new(AdaptiveColor::TRANSPARENT.light, rgb(0x4e4e4e))
                            } else {
                                AdaptiveColor::TRANSPARENT
                            }
                        })
                        .style_when(active, |style| {
                            style.bg(AdaptiveColor::rgb(0xffffff, 0x2f2f2f)).shadow_xs()
                        })
                        .focus_visible(|style| style.ring(px(2.0)).ring_color(border()))
                        .child(
                            text(label)
                                .font_family(GEIST)
                                .text_sm()
                                .font_weight(FontWeight::MEDIUM),
                        )
                        .child((!count.is_empty()).then(|| {
                            view()
                                .size(px(20.0))
                                .rounded_full()
                                .bg(muted().opacity(0.25))
                                .items_center()
                                .justify_center()
                                .child(text(count).font_family(GEIST).text_xs())
                        }))
                }),
        )
}

fn compact_documents(selected: Signal<Option<SharedString>>) -> View {
    let content = DOCUMENT_VIEWS
        .into_iter()
        .fold(SelectContent::new(), |content, (id, label, _)| {
            content.item(SelectItem::new(id, label))
        });
    let outline = move || selected.with(|value| value.as_deref() == Some("outline"));
    view()
        .w(move || px(if outline() { 96.0 } else { 168.0 }))
        .min_w(px(0.0))
        .flex_shrink(1.0)
        .child(
            Select::new(
                "Document views",
                SelectTrigger::new(SelectValue::new("Outline")).surface(document_select_surface(
                    move || {
                        selected.with(|value| {
                            DOCUMENT_VIEWS
                                .iter()
                                .find(|(id, _, _)| value.as_deref() == Some(*id))
                                .map_or("Outline", |(_, label, _)| *label)
                                .into()
                        })
                    },
                )),
                content,
            )
            .value(selected),
        )
}

fn document_pagination(
    pager: DataTablePagination,
    detailed: impl Fn() -> bool + Copy + 'static,
) -> View {
    const SIZES: [usize; 5] = [10, 20, 30, 40, 50];
    let first = move || pager.page() == 0;
    let last = move || pager.page() + 1 >= pager.page_count();
    view()
        .test_id("blocks-dashboard-pagination")
        .h(px(32.0))
        .px_4()
        .flex_row()
        .items_center()
        .justify_between()
        .child(when(detailed, move || {
            text(move || {
                format!(
                    "{} of {} row(s) selected.",
                    pager.selected_count(),
                    pager.row_count()
                )
            })
            .font_family(GEIST)
            .text_sm()
            .text_color(muted())
        }))
        .child(
            view()
                .flex_row()
                .items_center()
                .gap_8()
                .style_when(move || !detailed(), |style| style.flex_1())
                .child(when(detailed, move || {
                    let options = SIZES
                        .into_iter()
                        .fold(SelectContent::new(), |options, size| {
                            let value = size.to_string();
                            options.item(SelectItem::new(value.clone(), value))
                        });
                    view()
                        .flex_row()
                        .items_center()
                        .gap_2()
                        .child(
                            text("Rows per page")
                                .font_family(GEIST)
                                .text_sm()
                                .font_weight(FontWeight::MEDIUM),
                        )
                        .child(
                            view().w(px(80.0)).child(
                                Select::new(
                                    "Rows per page",
                                    SelectTrigger::new(SelectValue::new("10")).surface(
                                        document_select_surface(move || {
                                            pager.page_size().to_string().into()
                                        }),
                                    ),
                                    options,
                                )
                                .default_value(pager.page_size().to_string())
                                .on_change(move |value| {
                                    if let Some(size) = value
                                        .and_then(|value| value.parse::<usize>().ok())
                                        .filter(|size| SIZES.contains(size))
                                    {
                                        pager.set_page_size(size);
                                    }
                                }),
                            ),
                        )
                }))
                .child(
                    text(move || format!("Page {} of {}", pager.page() + 1, pager.page_count()))
                        .font_family(GEIST)
                        .text_sm()
                        .font_weight(FontWeight::MEDIUM)
                        .flex_shrink_0(),
                )
                .child(when(move || !detailed(), || view().flex_1()))
                .child(
                    view()
                        .flex_row()
                        .items_center()
                        .gap_2()
                        .child(when(detailed, move || {
                            page_button(
                                "Go to first page",
                                "m7 4-4 4 4 4m6-8-4 4 4 4",
                                first,
                                move || pager.set_page(0),
                            )
                        }))
                        .child(page_button(
                            "Go to previous page",
                            "m10 4-4 4 4 4",
                            first,
                            move || pager.set_page(pager.page().saturating_sub(1)),
                        ))
                        .child(page_button(
                            "Go to next page",
                            "m6 4 4 4-4 4",
                            last,
                            move || pager.set_page(pager.page() + 1),
                        ))
                        .child(when(detailed, move || {
                            page_button(
                                "Go to last page",
                                "m3 4 4 4-4 4m6-8 4 4-4 4",
                                last,
                                move || pager.set_page(pager.page_count() - 1),
                            )
                        })),
                ),
        )
}

fn page_button(
    label: &'static str,
    path: &'static str,
    disabled: impl Fn() -> bool + 'static,
    press: impl Fn() + 'static,
) -> View {
    empty_button()
        .accessibility_label(label)
        .variant(ButtonVariant::Outline)
        .size(ButtonSize::Icon)
        .radius(8.0)
        .icon_start(icon(path, false))
        .style_with(document_outline)
        .disabled(disabled)
        .on_press(press)
}

fn document_table(state: Dashboard) -> DataTable<Value> {
    let count = state.added.get();
    let extras = (1..=count).rev().map(|number| {
        serde_json::json!({
            "id": -(number as i64),
            "header": format!("Untitled section {number}"), "type": "Narrative",
            "status": "In Process", "target": "0", "limit": "0", "reviewer": "Assign reviewer"
        })
    });
    let rows = extras.chain(RECORDS.iter().cloned()).collect();
    DataTable::new(
        "Dashboard documents",
        rows,
        vec![
            DataTableColumn::reorder_handle(),
            DataTableColumn::new("Header", 303.58, |row: &Value| {
                text(field(row, "header").to_owned())
                    .font_family(GEIST)
                    .font_weight(FontWeight::MEDIUM)
                    .text_sm()
                    .truncate()
            })
            .grow_proportionally()
            .always_visible(),
            DataTableColumn::new("Section Type", 144.0, |row: &Value| table_tag(row, "type"))
                .grow_proportionally(),
            DataTableColumn::new("Status", 104.61, |row: &Value| table_tag(row, "status"))
                .grow_proportionally(),
            DataTableColumn::new("Target", 80.0, move |row: &Value| {
                document_number(state, row, "target", "Target")
            })
            .grow_proportionally()
            .align_end(),
            DataTableColumn::new("Limit", 80.0, move |row: &Value| {
                document_number(state, row, "limit", "Limit")
            })
            .grow_proportionally()
            .align_end(),
            DataTableColumn::new("Reviewer", 168.0, move |row: &Value| {
                document_reviewer(state, row)
            })
            .grow_proportionally(),
            DataTableColumn::new("", 48.0, |_: &Value| document_row_menu())
                .grow_proportionally()
                .always_visible(),
        ],
    )
    .selection_column(1, 24.0)
    .selection_inset(8.0)
    .selection_checkbox(Checkbox::outline)
    .header_background(AdaptiveColor::new(rgb(0xf5f5f5), rgb(0x262626)))
    .overlay_row_dividers()
    .row_height(53.0)
}
fn field<'a>(row: &'a Value, key: &str) -> &'a str {
    row.get(key).and_then(Value::as_str).unwrap_or_default()
}

fn document_number(state: Dashboard, row: &Value, name: &'static str, label: &'static str) -> View {
    let key = (row["id"].as_i64().unwrap_or_default(), name);
    let value = signal(state.document_edits.with(|edits| {
        edits
            .get(&key)
            .map_or_else(|| field(row, name).to_owned(), ToString::to_string)
    }));
    let title = field(row, "header").to_owned();
    view().w_full().items_start().child(
        input()
            .label(label)
            .value(value)
            .style_with(document_number_style)
            .hover(|style| style.bg(AdaptiveColor::new(rgba(0xe5e5e54d), rgba(0xffffff0b))))
            .focus_visible(|style| {
                document_control_focus(
                    style.bg(AdaptiveColor::new(rgb(0xffffff), rgba(0xffffff0b))),
                )
            })
            .on_change(move |text: &str| {
                let text = text.to_owned();
                value.set(text.clone());
                state
                    .document_edits
                    .with(|edits| edits.insert(key, text.into()));
            })
            .on_submit(move |_: &str| {
                state.toaster.promise(
                    async {
                        timer(Duration::from_secs(1)).await;
                        Ok::<(), ()>(())
                    },
                    format!("Saving {title}"),
                    |_| Toast::new("Done").kind(ToastKind::Success),
                );
            }),
    )
}

fn document_number_style(style: StyleRefinement) -> StyleRefinement {
    style
        .w(px(64.0))
        .h(px(32.0))
        .px_3()
        .rounded(px(8.0))
        .border(px(1.0))
        .border_color(AdaptiveColor::TRANSPARENT)
        .bg(AdaptiveColor::TRANSPARENT)
        .font_family(GEIST)
        .text_size(|| px(if window().width.0 < 768.0 { 16.0 } else { 14.0 }))
        .text_color(foreground())
        .text_right()
}

fn document_reviewer(state: Dashboard, row: &Value) -> AnyElement {
    const ASSIGN: &str = "Assign reviewer";
    let reviewer = field(row, "reviewer");
    if reviewer != ASSIGN {
        return text(reviewer.to_owned())
            .font_family(GEIST)
            .text_sm()
            .truncate()
            .into_element();
    }
    let key = (row["id"].as_i64().unwrap_or_default(), "reviewer");
    let value = signal(state.document_edits.with(|edits| edits.get(&key).cloned()));
    let trigger = view()
        .test_id("blocks-dashboard-reviewer")
        .style_with(|style| document_reviewer_style(style).gap_2())
        .child(
            text(move || value.get().unwrap_or_else(|| ASSIGN.into()))
                .font_family(GEIST)
                .text_sm()
                .min_w(px(0.0))
                .flex_1()
                .truncate()
                .text_color(move || {
                    if value.with(Option::is_some) {
                        foreground()
                    } else {
                        muted()
                    }
                }),
        )
        .child(
            icon(CHEVRON_DOWN, false)
                .text_color(muted())
                .flex_shrink_0(),
        );
    let save = move |next: Option<SharedString>| {
        state.document_edits.with(|edits| {
            if let Some(next) = next {
                edits.insert(key, next);
            } else {
                edits.remove(&key);
            }
        });
    };
    if os() == Os::Web {
        return view()
            .w(px(152.0))
            .child(reviewer_popup::picker(trigger, value, save))
            .into_element();
    }
    let content = reviewer_popup::REVIEWERS.iter().fold(
        SelectContent::new()
            .align(Align::End)
            .align_item_with_trigger(false),
        |content, &reviewer| content.item(SelectItem::new(reviewer, reviewer)),
    );
    view()
        .w(px(152.0))
        .child(
            Select::new(
                "Reviewer",
                SelectTrigger::new(SelectValue::new(ASSIGN))
                    .surface(trigger.focus_visible(document_control_focus)),
                content,
            )
            .value(value)
            .on_change(save),
        )
        .into_element()
}

fn document_reviewer_style(style: StyleRefinement) -> StyleRefinement {
    style
        .flex_row()
        .items_center()
        .w_full()
        .h(px(32.0))
        .px_3()
        .rounded(px(8.0))
        .border(px(1.0))
        .border_color(document_reviewer_border())
        .bg(AdaptiveColor::new(rgba(0x00000000), rgba(0xffffff0b)))
}

fn document_reviewer_border() -> AdaptiveColor {
    AdaptiveColor::new(rgb(0xe5e5e5), rgba(0xffffff26))
}

fn document_control_focus(style: StyleRefinement) -> StyleRefinement {
    let ring = AdaptiveColor::new(rgb(0xa1a1a1), rgb(0x737373));
    style
        .border_color(ring)
        .ring(px(3.0))
        .ring_color(ring.opacity(0.5))
}

const DOCUMENT_ACTIONS: [&str; 4] = ["Edit", "Make a copy", "Favorite", "Delete"];

fn document_row_menu() -> AnyElement {
    let trigger = empty_button()
        .variant(ButtonVariant::Ghost)
        .size(ButtonSize::Icon)
        .radius(8.0)
        .accessibility_label("Open menu")
        .icon_start(icon(ROW_MORE, false).text_color(muted()))
        .surface();
    if os() == Os::Web && !is_desktop() {
        return anchored_document_menu(trigger);
    }
    DropdownMenu::new(
        DropdownMenuTrigger::render(trigger),
        DropdownMenuContent::new()
            .align(Align::End)
            .width(128)
            .children(
                DOCUMENT_ACTIONS[..3]
                    .iter()
                    .copied()
                    .map(DropdownMenuItem::new),
            )
            .child(dropdown_menu_separator())
            .child(DropdownMenuItem::new(DOCUMENT_ACTIONS[3]).destructive()),
    )
    .into_element()
}

fn anchored_document_menu(trigger: View) -> AnyElement {
    let anchor = element_ref();
    let open = signal(false);
    let dismiss = move || {
        open.set(false);
        anchor.focus();
    };
    view()
        .child(
            trigger
                .element_ref(&anchor)
                .accessibility_state(move || AccessibilityState {
                    expanded: Some(open.get()),
                    has_popup: true,
                    ..Default::default()
                })
                .on_press(move || open.update(|open| *open = !*open)),
        )
        .child(when(
            move || open.get(),
            move || {
                let panel = element_ref();
                let items: [ElementRef; DOCUMENT_ACTIONS.len()] =
                    std::array::from_fn(|_| element_ref());
                let focused = signal(None::<usize>);
                let positioned = signal(false);
                overlay()
                    .test_id("blocks-dashboard-row-menu")
                    .role(AccessibilityRole::Menu)
                    .focusable(true)
                    .element_ref(&panel)
                    .anchor_content(&anchor)
                    .placement(Placement::Bottom)
                    .align(Align::End)
                    .offset(px(4.0))
                    .margin(px(8.0))
                    .style_with(document_menu_style)
                    .on_position(move |_: &OverlayPosition| {
                        if !positioned.get_untracked() {
                            positioned.set(true);
                            panel.focus();
                        }
                    })
                    .on_press_outside(move |_: &Point<Points>| open.set(false))
                    .on_cancel(dismiss)
                    .capture_keys(KeyCapture::keys(
                        ["up", "down", "home", "end", "escape", "tab", "shift-tab"]
                            .into_iter()
                            .filter_map(|key| Keystroke::parse(key, os()).ok()),
                    ))
                    .on_key_down(move |event: &KeyEvent| {
                        if !event.default_prevented {
                            return;
                        }
                        let last = items.len() - 1;
                        let next = match event.key.as_ref() {
                            "ArrowDown" => {
                                focused.get_untracked().map_or(0, |i| (i + 1) % items.len())
                            }
                            "ArrowUp" => focused
                                .get_untracked()
                                .map_or(last, |i| i.checked_sub(1).unwrap_or(last)),
                            "Home" => 0,
                            "End" => last,
                            "Escape" => return dismiss(),
                            _ => return,
                        };
                        items[next].focus();
                    })
                    .children(
                        DOCUMENT_ACTIONS
                            .into_iter()
                            .enumerate()
                            .map(|(index, label)| {
                                let destructive = index == DOCUMENT_ACTIONS.len() - 1;
                                view()
                                    .child(destructive.then(|| {
                                        view().h(px(1.0)).mx(px(-4.0)).my_1().bg(border())
                                    }))
                                    .child(
                                        view()
                                            .role(AccessibilityRole::Menuitem)
                                            .label(label)
                                            .focusable(true)
                                            .element_ref(&items[index])
                                            .on_focus(move || focused.set(Some(index)))
                                            .on_press(dismiss)
                                            .h(px(32.0))
                                            .px_2()
                                            .rounded(px(4.0))
                                            .justify_center()
                                            .hover(|style| style.bg(secondary()))
                                            .focus_visible(|style| style.bg(secondary()))
                                            .child(
                                                text(label)
                                                    .font_family(GEIST)
                                                    .text_sm()
                                                    .text_color(if destructive {
                                                        AdaptiveColor::new(
                                                            rgb(0xe7000b),
                                                            rgb(0xff6467),
                                                        )
                                                    } else {
                                                        foreground()
                                                    }),
                                            ),
                                    )
                            }),
                    )
            },
        ))
        .into_element()
}

fn document_menu_style(style: StyleRefinement) -> StyleRefinement {
    style
        .w(px(128.0))
        .p_1()
        .rounded(px(8.0))
        .border(px(1.0))
        .border_color(border())
        .bg(paper())
        .shadow_md()
}

fn document_outline(style: StyleRefinement) -> StyleRefinement {
    style
        .border_color(document_reviewer_border())
        .bg(AdaptiveColor::new(rgb(0xffffff), rgba(0xffffff0b)))
        .shadow_xs()
}

fn document_select_surface(value: impl Fn() -> SharedString + 'static) -> View {
    view()
        .style_with(|style| document_reviewer_style(style).gap_1())
        .style_with(document_outline)
        .focus_visible(document_control_focus)
        .child(
            text(value)
                .font_family(GEIST)
                .text_sm()
                .min_w(px(0.0))
                .flex_1()
                .truncate()
                .text_color(foreground()),
        )
        .child(
            icon(CHEVRON_DOWN, false)
                .text_color(muted())
                .flex_shrink_0()
                .accessibility_elements_hidden(true),
        )
}

fn table_tag(row: &Value, key: &str) -> View {
    let label = field(row, key);
    let status = (key == "status").then(|| {
        let glyph = if label == "Done" {
            // Tabler's filled check has a transparent checkmark inside the circle.
            canvas(
                Painter::new()
                    .scale(0.5, 0.5)
                    .fill_style_from_view(SvgPaint::CurrentColor)
                    .fill_svg(concat!(
                        "M17 3.34a10 10 0 1 1 -14.995 8.984l-.005 -.324l.005 -.324",
                        "a10 10 0 0 1 14.995 -8.336zm-1.293 5.953a1 1 0 0 0 -1.32 -.083",
                        "l-.094 .083l-3.293 3.292l-1.293 -1.292l-.094 -.083",
                        "a1 1 0 0 0 -1.403 1.403l.083 .094l2 2l.094 .083",
                        "a1 1 0 0 0 1.226 0l.094 -.083l4 -4l.083 -.094a1 1 0 0 0 -.083 -1.32z"
                    )),
            )
            .size(px(12.0))
            .text_color(AdaptiveColor::rgb(0x00c950, 0x05df72))
        } else {
            block_icon(
                "M12 6v-3M16.25 7.75l2.15-2.15M18 12h3M16.25 16.25l2.15 2.15M12 18v3M7.75 16.25 5.6 18.4M6 12H3M7.75 7.75 5.6 5.6",
                12.0,
            )
            .text_color(muted())
        };
        glyph.flex_shrink_0().accessibility_elements_hidden(true)
    });
    view()
        .h(px(22.0))
        .px(px(6.0))
        .flex_row()
        .items_center()
        .gap_1()
        .rounded_full()
        .border(px(1.0))
        .border_color(AdaptiveColor::new(
            rgb(0xe5e5e5),
            rgb(0xffffff).opacity(0.1),
        ))
        .child(status)
        .child(
            text(label.to_owned())
                .font_family(GEIST)
                .font_weight(FontWeight::MEDIUM)
                .text_xs()
                .text_color(muted()),
        )
}
