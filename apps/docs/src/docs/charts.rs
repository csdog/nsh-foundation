use components::{
    button::{Button, ButtonSize, ButtonVariant},
    card::{Card, CardContent, CardDescription, CardHeader, CardTitle},
    chart::{ChartConfig, ChartContainer, ChartIndicator, ChartKind, ChartRow, ChartSeries},
};
use nsh_base::{
    plot::{Scale, SliceClass, arc, pie, plot, radial_grid, radial_line},
    theme,
};
use nsh_core::{
    AccessibilityCurrent, AccessibilityState, Checked,
    element::{RowAccessor, Rows},
    prelude::*,
};

pub(super) const CHARTS_PATH: &str = "/charts/area";

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub(crate) enum Category {
    Area,
    Bar,
    Line,
    Pie,
    Radar,
    Radial,
    Tooltip,
}

impl Category {
    const ALL: [Self; 7] = [
        Self::Area,
        Self::Bar,
        Self::Line,
        Self::Pie,
        Self::Radar,
        Self::Radial,
        Self::Tooltip,
    ];

    pub(super) fn path(self) -> &'static str {
        match self {
            Self::Area => CHARTS_PATH,
            Self::Bar => "/charts/bar",
            Self::Line => "/charts/line",
            Self::Pie => "/charts/pie",
            Self::Radar => "/charts/radar",
            Self::Radial => "/charts/radial",
            Self::Tooltip => "/charts/tooltip",
        }
    }

    fn label(self) -> &'static str {
        match self {
            Self::Area => "Area Charts",
            Self::Bar => "Bar Charts",
            Self::Line => "Line Charts",
            Self::Pie => "Pie Charts",
            Self::Radar => "Radar Charts",
            Self::Radial => "Radial Charts",
            Self::Tooltip => "Tooltips",
        }
    }

    pub(super) fn from_path(address: &str) -> Option<Self> {
        let url = url::Url::parse(address).ok();
        let path = url.as_ref().map_or_else(
            || address.split(['?', '#']).next().unwrap_or_default(),
            url::Url::path,
        );
        let path = path.trim_end_matches('/');
        if path == "/charts" {
            return Some(Self::Area);
        }
        Self::ALL
            .into_iter()
            .find(|category| category.path() == path)
    }
}

pub(super) fn page(
    category: impl Fn() -> Category + Copy + 'static,
    navigate: impl Fn(Category) + Copy + 'static,
    docs: impl Fn() + 'static,
) -> View {
    view().flex_1().min_h(px(0.0)).test_id("charts-page").child(
        scroll().flex_1().w_full().child(
            view().w_full().items_center().child(
                view()
                    .w_full()
                    .max_w(px(1440.0))
                    .style_with(|style| style.px(px(20.0)).pb(px(48.0)).gap(px(20.0)))
                    .style_when(
                        || window().width.0 >= 768.0,
                        |style| style.px(px(52.0)).gap(px(28.0)),
                    )
                    .child(hero(docs))
                    .child(
                        view()
                            .role(AccessibilityRole::Navigation)
                            .label("Chart categories")
                            .test_id("chart-categories")
                            .style_with(|style| style.flex_row().flex_wrap().gap(px(4.0)))
                            .children(
                                Category::ALL
                                    .into_iter()
                                    .map(|option| category_link(category, navigate, option)),
                            ),
                    )
                    .child(dynamic(move || examples(category()))),
            ),
        ),
    )
}

fn hero(docs: impl Fn() + 'static) -> View {
    view()
        .style_with(|style| style.items_center().pt(px(54.0)).pb(px(38.0)).gap(px(16.0)))
        .style_when(
            || window().width.0 >= 768.0,
            |style| style.pt(px(104.0)).pb(px(72.0)),
        )
        .child(
            text("Beautiful Charts & Graphs")
                .role(AccessibilityRole::Header)
                .style_with(|style| {
                    style
                        .text_center()
                        .text_size(px(36.0))
                        .font_weight(FontWeight::BOLD)
                })
                .style_when(
                    || window().width.0 >= 768.0,
                    |style| style.text_size(px(52.0)),
                ),
        )
        .child(
            text("A collection of ready-to-use chart components built with Native Shell. From basic charts to rich data displays, copy and paste into your apps.")
                .style_with(|style| {
                    style
                        .max_w(px(560.0))
                        .text_center()
                        .text_size(px(16.0))
                        .text_color(theme().muted_foreground)
                }),
        )
        .child(
            Button::new("Documentation")
                .on_press(docs)
                .role(AccessibilityRole::Link),
        )
}

fn category_link(
    category: impl Fn() -> Category + Copy + 'static,
    navigate: impl Fn(Category) + 'static,
    option: Category,
) -> View {
    Button::new(option.label())
        .size(ButtonSize::Small)
        .variant(ButtonVariant::Ghost)
        .on_press(move || navigate(option))
        .role(AccessibilityRole::Link)
        .accessibility_state(move || AccessibilityState {
            current: (category() == option).then_some(AccessibilityCurrent::Page),
            ..Default::default()
        })
        .style_when(
            move || category() == option,
            |style| style.bg(theme().muted).font_weight(FontWeight::SEMIBOLD),
        )
}

fn examples(category: Category) -> View {
    use ChartIndicator::{Dot, Hidden, Line};
    use ChartKind::{Area, Bar, Line as LineChart};
    let (featured, cards) = match category {
        Category::Area => (
            Some(interactive("Area Chart - Interactive", Area)),
            vec![
                cartesian_card("Area Chart", Area, Dot, false),
                cartesian_card("Area Chart - Legend", Area, Dot, true),
            ],
        ),
        Category::Bar => (
            Some(crate::examples::chart_examples::interactive_card().surface()),
            vec![
                cartesian_card("Bar Chart", Bar, Dot, false),
                cartesian_card("Bar Chart - Multiple", Bar, Dot, true),
            ],
        ),
        Category::Line => (
            Some(interactive("Line Chart - Interactive", LineChart)),
            vec![
                cartesian_card("Line Chart", LineChart, Dot, false),
                cartesian_card("Line Chart - Multiple", LineChart, Dot, true),
            ],
        ),
        Category::Pie => (
            None,
            vec![
                pie_card("Pie Chart", false, false),
                pie_card("Pie Chart - Donut", true, false),
                pie_card("Pie Chart - Donut Active", true, true),
            ],
        ),
        Category::Radar => (
            None,
            vec![
                radar_card("Radar Chart", false, false),
                radar_card("Radar Chart - Dots", true, false),
                radar_card("Radar Chart - Grid Circle", true, true),
            ],
        ),
        Category::Radial => (
            None,
            vec![
                radial_card("Radial Chart", false, false),
                radial_card("Radial Chart - Grid", true, false),
                radial_card("Radial Chart - Text", false, true),
            ],
        ),
        Category::Tooltip => (
            None,
            vec![
                cartesian_card("Tooltip - Default", Bar, Dot, true),
                cartesian_card("Tooltip - Line Indicator", Bar, Line, true),
                cartesian_card("Tooltip - No Indicator", Bar, Hidden, true),
            ],
        ),
    };

    view()
        .test_id("chart-examples")
        .style_with(|style| style.gap(px(17.0)))
        .child(featured)
        .child(
            view()
                .style_with(|style| style.flex_row().flex_wrap().gap(px(16.0)))
                .children(cards.into_iter().map(|card| {
                    view()
                        .w(|| {
                            let width = window().width.0.min(1440.0);
                            if width >= 1100.0 {
                                px((width - 104.0 - 34.0) / 3.0)
                            } else if width >= 768.0 {
                                px((width - 104.0 - 18.0) / 2.0)
                            } else {
                                px((width - 40.0).max(0.0))
                            }
                        })
                        .style_with(|style| style.min_w(px(0.0)))
                        .child(card)
                })),
        )
}

fn card(title: &'static str, description: &'static str, body: impl IntoElement) -> View {
    Card::new()
        .header(
            CardHeader::new()
                .title(CardTitle::new(title))
                .description(CardDescription::new(description)),
        )
        .content(CardContent::new(body))
        .surface()
}

const MONTHLY: [(&str, &str, f64, f64); 6] = [
    ("January", "Jan", 186.0, 80.0),
    ("February", "Feb", 305.0, 200.0),
    ("March", "Mar", 237.0, 120.0),
    ("April", "Apr", 73.0, 190.0),
    ("May", "May", 209.0, 130.0),
    ("June", "Jun", 214.0, 140.0),
];

fn cartesian(title: &'static str, kind: ChartKind, both: bool) -> ChartContainer {
    let mut series = vec![ChartSeries::new("desktop", "Desktop", || theme().chart_1)];
    if both {
        series.push(ChartSeries::new("mobile", "Mobile", || theme().chart_2));
    }
    ChartContainer::new(
        title,
        ChartConfig::new(series),
        MONTHLY
            .into_iter()
            .map(|(month, tick, desktop, mobile)| {
                ChartRow::new(month, [desktop, mobile]).tick(tick)
            })
            .collect(),
    )
    .kind(kind)
    .grid()
    .axis(6)
}

fn cartesian_card(
    title: &'static str,
    kind: ChartKind,
    indicator: ChartIndicator,
    both: bool,
) -> View {
    let chart = cartesian(title, kind, both)
        .height(216.0)
        .tooltip(indicator);
    card(
        title,
        "January - June 2024",
        if both { chart.legend() } else { chart },
    )
}

fn interactive(title: &'static str, kind: ChartKind) -> View {
    let selected = signal(0usize);
    let controls = view()
        .style_with(|style| style.flex_row().flex_wrap().gap(px(8.0)))
        .children(
            ["All visitors", "Desktop", "Mobile"]
                .into_iter()
                .enumerate()
                .map(|(index, label)| {
                    Button::new(label)
                        .size(ButtonSize::Small)
                        .variant(ButtonVariant::Outline)
                        .on_press(move || selected.set(index))
                        .accessibility_state(move || AccessibilityState {
                            pressed: Some(if selected.get() == index {
                                Checked::True
                            } else {
                                Checked::False
                            }),
                            ..Default::default()
                        })
                        .style_when(
                            move || selected.get() == index,
                            |style| style.bg(theme().muted),
                        )
                }),
        );
    card(
        title,
        "Showing total visitors for the last 6 months",
        view()
            .style_with(|style| style.gap(px(16.0)))
            .child(controls)
            .child(
                cartesian(title, kind, true)
                    .active_series(move || selected.get().checked_sub(1))
                    .height(248.0)
                    .tooltip(ChartIndicator::Dot)
                    .legend(),
            ),
    )
}

fn pie_card(title: &'static str, donut: bool, hover: bool) -> View {
    const VISITORS: [f64; 5] = [275.0, 200.0, 187.0, 173.0, 90.0];
    let chart = plot()
        .w_full()
        .h(px(212.0))
        .accessibility_label(title)
        .data(Rows::from_columns(
            VISITORS.len(),
            [("visitors".into(), VISITORS.to_vec())],
        ))
        .child(
            pie()
                .value(RowAccessor::key("visitors"))
                .inner_radius(px(if donut { 55.0 } else { 0.0 }))
                .outer_radius(px(96.0))
                .pad_angle(Radians(0.02))
                .hover_lift(px(if hover { 9.0 } else { 0.0 }))
                .slice_class(SliceClass::from_fn(|index| {
                    [
                        "fill-chart-1",
                        "fill-chart-2",
                        "fill-chart-3",
                        "fill-chart-4",
                        "fill-chart-5",
                    ][index % 5]
                        .into()
                })),
        );
    card(title, "January - June 2024", chart)
}

fn radar_card(title: &'static str, dots: bool, circular: bool) -> View {
    let chart = plot()
        .w_full()
        .h(px(212.0))
        .accessibility_label(title)
        .data(Rows::from_columns(
            MONTHLY.len(),
            [(
                "visitors".into(),
                MONTHLY.map(|(_, _, desktop, _)| desktop).to_vec(),
            )],
        ))
        .y_scale(Scale::Linear {
            domain: Some([0.0, 320.0]),
            reverse: false,
        })
        .child(
            radial_grid()
                .rings(vec![80.0, 160.0, 240.0, 320.0])
                .outer_radius(px(94.0))
                .circular(circular)
                .spokes(true)
                .stroke_color(|| theme().border),
        )
        .child(
            radial_line()
                .radius(RowAccessor::key("visitors"))
                .outer_radius(px(94.0))
                .closed(true)
                .dot(dots)
                .fill_color(|| theme().chart_1.opacity(0.24))
                .stroke_color(|| theme().chart_1)
                .stroke_width(px(2.0)),
        );
    card(title, "Showing total visitors for the last 6 months", chart)
}

fn radial_card(title: &'static str, grid: bool, with_text: bool) -> View {
    let chart = plot()
        .w_full()
        .h(px(212.0))
        .accessibility_label(title)
        .y_scale(Scale::Linear {
            domain: Some([0.0, 100.0]),
            reverse: false,
        })
        .when(grid, |chart| {
            chart.child(
                radial_grid()
                    .rings(vec![25.0, 50.0, 75.0, 100.0])
                    .circular(true)
                    .stroke_color(|| theme().border),
            )
        })
        .child(
            arc()
                .inner_radius(px(62.0))
                .outer_radius(px(96.0))
                .fill_color(|| theme().muted),
        )
        .child(
            arc()
                .inner_radius(px(62.0))
                .outer_radius(px(96.0))
                .end_angle(Radians(std::f32::consts::TAU * 0.72))
                .corner_radius(px(5.0))
                .fill_color(|| theme().chart_1),
        );
    card(
        title,
        "January - June 2024",
        view()
            .style_with(|style| style.relative().items_center().justify_center())
            .child(chart)
            .when(with_text, |body| {
                body.child(
                    view()
                        .style_with(|style| style.absolute().items_center())
                        .child(text("1,260").text_2xl().font_weight(FontWeight::BOLD))
                        .child(
                            text("Visitors")
                                .text_sm()
                                .text_color(|| theme().muted_foreground),
                        ),
                )
            }),
    )
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn category_paths_accept_direct_navigation_and_reject_unknown_sections() {
        for category in Category::ALL {
            assert_eq!(Category::from_path(category.path()), Some(category));
        }
        assert_eq!(Category::from_path("/charts"), Some(Category::Area));
        assert_eq!(
            Category::from_path("https://docs.example/charts/pie/?x=1#legend"),
            Some(Category::Pie),
        );
        assert_eq!(Category::from_path("/charts/pie-extra"), None);
        assert_eq!(Category::from_path("/charts/radar/off"), None);
    }
}
