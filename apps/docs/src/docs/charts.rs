use components::{
    button::{Button, ButtonSize, ButtonVariant},
    card::{Card, CardContent, CardDescription, CardHeader, CardTitle},
    chart::{
        ChartConfig, ChartContainer, ChartIndicator, ChartKind, ChartLegendContent, ChartRow,
        ChartSeries, ChartTooltipContent, ChartTooltipRow, format_value,
    },
};
use nsh_base::{
    plot::{
        AreaY0, AxisPlacement, BandScale, BarCornerRadii, ColorScale, Curve, OrdinalScale,
        PlotAccessibilityValue, Scale, SliceClass, TickFormat, TooltipPlacement, arc, area, bar,
        grid, pie, plot, plot_axis, radial_grid, radial_line,
    },
    theme,
};
use nsh_core::{
    AccessibilityCurrent, AccessibilityState, Checked,
    element::{RowAccessor, RowText, Rows},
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
                    .style_with(|style| style.px(px(24.0)).pb(px(48.0)).gap(px(20.0)))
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
        .style_with(|style| style.items_center().pt(px(54.0)).pb(px(30.0)).gap(px(16.0)))
        .style_when(
            || window().width.0 >= 768.0,
            |style| style.pt(px(120.0)).pb(px(120.0)),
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
            [
                ("Area Chart", AreaSpec::Natural),
                ("Area Chart - Linear", AreaSpec::Linear),
                ("Area Chart - Step", AreaSpec::Step),
                ("Area Chart - Legend", AreaSpec::Legend),
                ("Area Chart - Stacked", AreaSpec::Stacked),
                ("Area Chart - Stacked Expanded", AreaSpec::Expanded),
                ("Area Chart - Icons", AreaSpec::Icons),
                ("Area Chart - Gradient", AreaSpec::Gradient),
                ("Area Chart - Axes", AreaSpec::Axes),
            ]
            .into_iter()
            .map(|(title, example)| area_example(title, example))
            .collect(),
        ),
        Category::Bar => (
            Some(crate::examples::chart_examples::interactive_card().surface()),
            [
                ("Bar Chart", BarSpec::Default),
                ("Bar Chart - Horizontal", BarSpec::Horizontal),
                ("Bar Chart - Multiple", BarSpec::Multiple),
                ("Bar Chart - Stacked + Legend", BarSpec::Stacked),
                ("Bar Chart - Label", BarSpec::Label),
                ("Bar Chart - Custom Label", BarSpec::CustomLabel),
                ("Bar Chart - Mixed", BarSpec::Mixed),
                ("Bar Chart - Active", BarSpec::Active),
                ("Bar Chart - Negative", BarSpec::Negative),
            ]
            .into_iter()
            .map(|(title, example)| bar_example(title, example))
            .collect(),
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

    let uses_manifest_spacing = matches!(category, Category::Area | Category::Bar);
    view()
        .test_id("chart-examples")
        .style_with(|style| style.gap(px(17.0)))
        .child(featured.map(|card| {
            view()
                .when(uses_manifest_spacing, |slot| slot.min_h(px(527.0)))
                .child(card)
        }))
        .child(
            view()
                .style_with(|style| style.flex_row().flex_wrap().gap(px(38.0)))
                .children(cards.into_iter().map(|card| {
                    view()
                        .w(|| {
                            let width = window().width.0.min(1440.0);
                            if width >= 1100.0 {
                                px((width - 104.0 - 76.0) / 3.0)
                            } else if width >= 768.0 {
                                px((width - 104.0 - 38.0) / 2.0)
                            } else {
                                px((width - 48.0).max(0.0))
                            }
                        })
                        .style_with(|style| style.min_w(px(0.0)))
                        .when(uses_manifest_spacing, |slot| slot.min_h(px(506.0)))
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

#[derive(Clone, Copy, PartialEq, Eq)]
enum AreaSpec {
    Natural,
    Linear,
    Step,
    Legend,
    Stacked,
    Expanded,
    Icons,
    Gradient,
    Axes,
}

#[derive(Clone, Copy, PartialEq, Eq)]
enum BarSpec {
    Default,
    Horizontal,
    Multiple,
    Stacked,
    Label,
    CustomLabel,
    Mixed,
    Active,
    Negative,
}

type Values = (&'static str, &'static str, [f64; 3]);

const BROWSERS: [Values; 5] = [
    ("Chrome", "Chrome", [275.0, 0.0, 0.0]),
    ("Safari", "Safari", [200.0, 0.0, 0.0]),
    ("Firefox", "Firefox", [187.0, 0.0, 0.0]),
    ("Edge", "Edge", [173.0, 0.0, 0.0]),
    ("Other", "Other", [90.0, 0.0, 0.0]),
];

fn monthly_values() -> [Values; 6] {
    MONTHLY
        .map(|(name, abbreviation, desktop, mobile)| (name, abbreviation, [desktop, mobile, 0.0]))
}

fn series_color(index: usize) -> AdaptiveColor {
    let theme = theme();
    [
        theme.chart_1,
        theme.chart_2,
        theme.chart_3,
        theme.chart_4,
        theme.chart_5,
    ][index]
}

struct ChartShape {
    horizontal: bool,
    axes: bool,
    row_labels: bool,
    bounds: [f64; 2],
    indicator: ChartIndicator,
    icons: bool,
    palette: Option<OrdinalScale>,
}

fn detailed_chart(
    title: &'static str,
    rows: Vec<Values>,
    series: Vec<ChartSeries>,
    shape: ChartShape,
    marks: Vec<AnyElement>,
) -> impl IntoElement {
    let hovered = signal(None::<u32>);
    let rows = std::rc::Rc::new(rows);
    let accessibility_rows = rows.clone();
    let tick_rows = rows.clone();
    let tooltip_rows = rows.clone();
    let series_count = series.len();
    let axis_labels = TickFormat::from_fn(move |value, _| {
        tick_rows
            .get(value as usize)
            .map_or_else(SharedString::default, |row| row.1.into())
    });
    let linear = Scale::Linear {
        domain: Some(shape.bounds),
        reverse: false,
    };
    let bands = Scale::Band(BandScale::default());
    let (x_scale, y_scale) = if shape.horizontal {
        (linear, bands)
    } else {
        (bands, linear)
    };
    let axis = if shape.horizontal {
        AxisPlacement::Left
    } else {
        AxisPlacement::Bottom
    };
    let data = Rows::from_columns(
        rows.len(),
        (0..series_count).map(|column| {
            (
                ["first", "second", "third"][column].into(),
                rows.iter().map(|row| row.2[column]).collect(),
            )
        }),
    );
    plot()
        .w_full()
        .h(|| {
            px(if window().width.0 >= 768.0 {
                248.0
            } else {
                204.0
            })
        })
        .data(data)
        .x_scale(x_scale)
        .y_scale(y_scale)
        .accessibility_label(title)
        .accessibility_value(move || {
            let row = accessibility_rows.get(hovered.get()? as usize)?;
            let values = row.2[..series_count]
                .iter()
                .map(|value| format_value(*value))
                .collect::<Vec<_>>()
                .join(", ");
            Some(PlotAccessibilityValue {
                text: Some(format!("{}, {values}", row.0).into()),
                ..Default::default()
            })
        })
        .on_hover_change(move |index: &Option<u32>| hovered.set(*index))
        .focus_visible(|style| style.ring(px(2.0)).ring_color(theme().ring))
        .tooltip_placement(TooltipPlacement::Pointer)
        .tooltip_offset(px(8.0))
        .tooltip_content(dynamic(move || {
            let row = tooltip_rows.get(hovered.get()? as usize)?;
            if shape.icons {
                return Some(icon_tooltip(row));
            }
            let entries = series
                .iter()
                .enumerate()
                .map(|(index, series)| ChartTooltipRow::new(series.clone(), row.2[index]))
                .collect();
            Some(
                ChartTooltipContent::new(row.0, entries)
                    .indicator(shape.indicator)
                    .surface(),
            )
        }))
        .when(!shape.horizontal, |plot| {
            plot.child(
                grid()
                    .ticks(4)
                    .stroke_width(px(1.0))
                    .stroke_color(|| theme().border),
            )
        })
        .when(shape.row_labels, |plot| {
            plot.child(plot_axis().placement(axis).format(axis_labels).label_class(
                if shape.horizontal {
                    "pr-2 text-xs text-muted-foreground"
                } else {
                    "pt-2 text-xs text-muted-foreground"
                },
            ))
        })
        .when(shape.axes, |plot| {
            plot.child(
                plot_axis()
                    .placement(AxisPlacement::Left)
                    .ticks(4)
                    .label_class("pr-2 text-xs text-muted-foreground"),
            )
        })
        .map(|plot| match shape.palette {
            Some(palette) => plot.color_scale(ColorScale::Ordinal(palette)),
            None => plot,
        })
        .children(marks)
}

fn icon_tooltip(row: &Values) -> View {
    view()
        .test_id("chart-tooltip-content")
        .style_with(|style| {
            style
                .px(px(10.0))
                .py(px(7.0))
                .gap(px(5.0))
                .rounded(px(8.0))
                .border(px(1.0))
                .border_color(theme().border)
                .bg(theme().background)
        })
        .child(text(row.0).text_xs().font_weight(FontWeight::MEDIUM))
        .children(
            [("↘", "Desktop"), ("↗", "Mobile")]
                .into_iter()
                .enumerate()
                .map(|(index, (icon, label))| {
                    view()
                        .style_with(|style| style.flex_row().items_center().gap(px(6.0)))
                        .child(text(icon).text_sm().accessibility_elements_hidden(true))
                        .child(text(label).text_xs())
                        .child(text(format_value(row.2[index])).text_xs().tabular_nums())
                }),
        )
}

fn manifest_card(
    title: &'static str,
    description: &'static str,
    period: &'static str,
    body: impl IntoElement,
    legend: Option<ChartConfig>,
) -> View {
    card(
        title,
        description,
        view()
            .style_with(|style| style.gap(px(14.0)))
            .child(body)
            .child(legend.map(ChartLegendContent::new))
            .child(
                view()
                    .style_with(|style| style.gap(px(5.0)))
                    .child(
                        text("Trending up by 5.2% this month ↗")
                            .text_sm()
                            .font_weight(FontWeight::MEDIUM),
                    )
                    .child(
                        text(period)
                            .text_sm()
                            .text_color(|| theme().muted_foreground),
                    ),
            ),
    )
    .min_h(|| {
        px(if window().width.0 >= 768.0 {
            389.0
        } else {
            345.0
        })
    })
}

fn area_example(title: &'static str, example: AreaSpec) -> View {
    let single = matches!(
        example,
        AreaSpec::Natural | AreaSpec::Linear | AreaSpec::Step
    );
    let expanded = example == AreaSpec::Expanded;
    let curve = match example {
        AreaSpec::Linear => Curve::Linear,
        AreaSpec::Step => Curve::StepAfter,
        _ => Curve::Natural,
    };
    let mut rows = monthly_values();
    if expanded {
        for (row, other) in rows
            .iter_mut()
            .zip([45.0, 100.0, 150.0, 50.0, 100.0, 160.0])
        {
            row.2[2] = other;
        }
    }
    let count = if single {
        1
    } else if expanded {
        3
    } else {
        2
    };
    let series: Vec<_> = ["Desktop", "Mobile", "Other"]
        .into_iter()
        .take(count)
        .enumerate()
        .map(|(index, label)| {
            ChartSeries::new(["first", "second", "third"][index], label, move || {
                series_color(index)
            })
        })
        .collect();
    let legend = matches!(example, AreaSpec::Legend | AreaSpec::Icons)
        .then(|| ChartConfig::new(series.clone()));
    let colors = (0..count).rev();
    let marks = colors
        .map(|index| {
            let edge = move |row: usize, first: usize| {
                let values = rows[row].2;
                let total = values[first..count].iter().sum::<f64>();
                if expanded {
                    total * 100.0 / values.iter().sum::<f64>()
                } else {
                    total
                }
            };
            let mut mark = area()
                .curve(curve)
                .y0(Some(AreaY0::from(RowAccessor::from_fn(move |row| {
                    edge(row, index + 1)
                }))))
                .y1(RowAccessor::from_fn(move |row| edge(row, index)))
                .stroke_color(move || series_color(index))
                .stroke_width(px(1.0));
            if example == AreaSpec::Gradient {
                mark = mark.background_class(if index == 0 {
                    "bg-linear-to-b from-chart-1/80 to-chart-1/10"
                } else {
                    "bg-linear-to-b from-chart-2/80 to-chart-2/10"
                });
            } else {
                mark = mark.fill_color(move || series_color(index).opacity(0.4));
            }
            mark.into_element()
        })
        .collect::<Vec<_>>();
    let bounds = if expanded {
        [0.0, 100.0]
    } else if single {
        [0.0, 320.0]
    } else {
        [0.0, 520.0]
    };
    manifest_card(
        title,
        "Showing total visitors for the last 6 months",
        "January - June 2024",
        detailed_chart(
            title,
            rows.to_vec(),
            series,
            ChartShape {
                horizontal: false,
                axes: example == AreaSpec::Axes,
                row_labels: true,
                bounds,
                indicator: ChartIndicator::Line,
                icons: example == AreaSpec::Icons,
                palette: None,
            },
            marks,
        ),
        legend,
    )
}

fn bar_example(title: &'static str, example: BarSpec) -> View {
    let horizontal = matches!(
        example,
        BarSpec::Horizontal | BarSpec::CustomLabel | BarSpec::Mixed
    );
    let paired = matches!(example, BarSpec::Multiple | BarSpec::Stacked);
    let browsers = matches!(example, BarSpec::Mixed | BarSpec::Active);
    let negative = example == BarSpec::Negative;
    let mut rows = if browsers {
        BROWSERS.to_vec()
    } else {
        monthly_values().to_vec()
    };
    if example == BarSpec::Active {
        rows[0].2[0] = 187.0;
        rows[2].2[0] = 275.0;
    }
    if negative {
        for (row, value) in rows
            .iter_mut()
            .zip([186.0, 205.0, -207.0, 173.0, -209.0, 214.0])
        {
            row.2[0] = value;
        }
    }
    let mut series = vec![ChartSeries::new(
        "first",
        if browsers || negative {
            "Visitors"
        } else {
            "Desktop"
        },
        || series_color(0),
    )];
    if paired {
        series.push(ChartSeries::new("second", "Mobile", || series_color(1)));
    }
    let labels = rows.clone();
    let mut primary = bar()
        .value(RowAccessor::key("first"))
        .corner_radii(BarCornerRadii::all(px(if paired { 4.0 } else { 6.0 })));
    let palette = if browsers || negative {
        primary = primary.color(RowText::from_fn({
            let rows = rows.clone();
            move |index| {
                if negative {
                    if rows[index].2[0] < 0.0 {
                        "negative".into()
                    } else {
                        "positive".into()
                    }
                } else {
                    rows[index].0.into()
                }
            }
        }));
        let color = |index| {
            let color = series_color(index);
            if dark() { color.dark } else { color.light }
        };
        if negative {
            Some(OrdinalScale::new(
                ["positive", "negative"],
                [color(0), color(1)],
            ))
        } else {
            Some(OrdinalScale::new(
                rows.iter().map(|row| row.0),
                (0..rows.len()).map(|index| {
                    if example == BarSpec::Active && index == 2 {
                        color(index).opacity(0.8)
                    } else {
                        color(index)
                    }
                }),
            ))
        }
    } else {
        primary =
            primary.fill_color(move || series_color(usize::from(example == BarSpec::CustomLabel)));
        None
    };
    primary = match example {
        BarSpec::Label | BarSpec::CustomLabel => primary
            .label(RowText::from_fn(move |index| {
                format_value(labels[index].2[0]).into()
            }))
            .label_class("text-xs text-foreground"),
        BarSpec::Negative => primary
            .label(RowText::from_fn(move |index| labels[index].1.into()))
            .label_class("text-xs text-foreground"),
        BarSpec::Active => primary.inactive_opacity(Some(percentage(0.45))),
        BarSpec::Stacked => primary.stack("visitors"),
        _ => primary,
    };
    let mut marks = vec![primary.into_element()];
    if paired {
        let secondary = bar()
            .value(RowAccessor::key("second"))
            .corner_radii(BarCornerRadii::all(px(4.0)))
            .fill_color(|| series_color(1))
            .when(example == BarSpec::Stacked, |bar| bar.stack("visitors"));
        marks.push(secondary.into_element());
    }
    let legend = (example == BarSpec::Stacked).then(|| ChartConfig::new(series.clone()));
    let bounds = if negative {
        [-250.0, 250.0]
    } else if example == BarSpec::Stacked {
        [0.0, 520.0]
    } else {
        [0.0, 340.0]
    };
    manifest_card(
        title,
        "January - June 2024",
        "Showing total visitors for the last 6 months",
        detailed_chart(
            title,
            rows,
            series,
            ChartShape {
                horizontal,
                axes: false,
                row_labels: !negative,
                bounds,
                indicator: if negative {
                    ChartIndicator::Hidden
                } else {
                    ChartIndicator::Dot
                },
                icons: false,
                palette,
            },
            marks,
        ),
        legend,
    )
}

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
