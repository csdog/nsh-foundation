use components::chart::{
    ChartConfig, ChartIndicator, ChartSeries, ChartTooltipContent, ChartTooltipRow, format_value,
};
use nsh_base::{
    plot::{
        BandScale, BarCornerRadii, PlotAccessibilityValue, PlotText, PlotTextAlign, Scale,
        TickFormat, TooltipPlacement, arc, bar, plot, plot_axis, plot_label, radial_grid,
        radial_line,
    },
    theme,
};
use nsh_core::{
    SvgPaint,
    canvas::{LineCap, LineJoin},
    element::{RowAccessor, Rows},
    prelude::*,
};

use super::{card, manifest_card, monthly_values, series_color};

#[derive(Clone, Copy, PartialEq, Eq)]
enum Radar {
    Standard,
    Dots,
    Lines,
    Labels,
    CustomGrid,
    NoGrid,
    Circles,
    CirclesWithoutSpokes,
    FilledCircles,
    FilledGrid,
    Multiple,
    Legend,
}

pub(super) fn radar_examples() -> Vec<View> {
    [
        ("Radar Chart", Radar::Standard),
        ("Radar Chart - Dots", Radar::Dots),
        ("Radar Chart - Lines Only", Radar::Lines),
        ("Radar Chart - Custom Label", Radar::Labels),
        ("Radar Chart - Grid Custom", Radar::CustomGrid),
        ("Radar Chart - Grid None", Radar::NoGrid),
        ("Radar Chart - Grid Circle", Radar::Circles),
        (
            "Radar Chart - Grid Circle - No lines",
            Radar::CirclesWithoutSpokes,
        ),
        ("Radar Chart - Grid Circle Filled", Radar::FilledCircles),
        ("Radar Chart - Grid Filled", Radar::FilledGrid),
        ("Radar Chart - Multiple", Radar::Multiple),
        ("Radar Chart - Legend", Radar::Legend),
    ]
    .into_iter()
    .map(|(title, example)| radar_example(title, example))
    .collect()
}

fn radar_example(title: &'static str, example: Radar) -> View {
    let mut rows = monthly_values();
    match example {
        Radar::FilledCircles | Radar::FilledGrid => {
            for (row, value) in rows
                .iter_mut()
                .zip([186.0, 285.0, 237.0, 203.0, 209.0, 264.0])
            {
                row.2[0] = value;
            }
        }
        Radar::Lines => {
            for (row, values) in rows.iter_mut().zip([
                [186.0, 160.0],
                [185.0, 170.0],
                [207.0, 180.0],
                [173.0, 160.0],
                [160.0, 190.0],
                [174.0, 204.0],
            ]) {
                row.2[..2].copy_from_slice(&values);
            }
        }
        Radar::Labels | Radar::Multiple | Radar::Legend => {}
        Radar::CirclesWithoutSpokes => rows[3].2[0] = 203.0,
        _ => rows[3].2[0] = 273.0,
    }
    let paired = matches!(
        example,
        Radar::Lines | Radar::Labels | Radar::Multiple | Radar::Legend
    );
    let circle = matches!(
        example,
        Radar::Circles | Radar::CirclesWithoutSpokes | Radar::FilledCircles
    );
    let spokes = !matches!(
        example,
        Radar::Lines | Radar::CustomGrid | Radar::CirclesWithoutSpokes
    );
    let dots = matches!(
        example,
        Radar::Dots | Radar::NoGrid | Radar::Circles | Radar::CirclesWithoutSpokes
    );
    let domain = if example == Radar::Lines {
        240.0
    } else {
        320.0
    };
    let hovered = signal(None::<u32>);
    let series = [
        ChartSeries::new("desktop", "Desktop", || series_color(0)),
        ChartSeries::new("mobile", "Mobile", || series_color(1)),
    ];
    let legend = (example == Radar::Legend).then(|| ChartConfig::new(series.clone()));
    let marks = (0..if paired { 2 } else { 1 })
        .map(|index| {
            let fill = match (example, index) {
                (Radar::Lines, _) => 0.0,
                (Radar::FilledCircles | Radar::FilledGrid, _) => 0.5,
                (_, 1) => 0.45,
                _ => 0.6,
            };
            radial_line()
                .radius(RowAccessor::key(if index == 0 {
                    "desktop"
                } else {
                    "mobile"
                }))
                .outer_radius(px(95.0))
                .closed(true)
                .dot(dots)
                .dot_style(move |style| style.size(px(7.0)).rounded_full().bg(series_color(index)))
                .hover_dot_style(move |style| {
                    style.size(px(8.0)).rounded_full().bg(series_color(index))
                })
                .fill_color(move || series_color(index).opacity(fill))
                .stroke_color(move || {
                    if example == Radar::Lines || dots {
                        series_color(index)
                    } else {
                        AdaptiveColor::TRANSPARENT
                    }
                })
                .stroke_width(px(1.5))
                .into_element()
        })
        .collect::<Vec<_>>();
    let labels = rows
        .iter()
        .enumerate()
        .flat_map(|(index, row)| {
            let angle = std::f64::consts::TAU * index as f64 / rows.len() as f64;
            let x = 50.0 + 42.0 * angle.sin();
            let y = domain * (0.48 + 0.45 * angle.cos());
            let month = PlotText::new(row.0, x, y)
                .align(PlotTextAlign::Center)
                .class("text-xs text-muted-foreground");
            if example == Radar::Labels {
                vec![
                    PlotText::new(
                        format!("{}/{}", format_value(row.2[0]), format_value(row.2[1])),
                        x,
                        y + domain * 0.055,
                    )
                    .align(PlotTextAlign::Center)
                    .class("text-xs font-medium text-foreground"),
                    month,
                ]
            } else {
                vec![month]
            }
        })
        .collect::<Vec<_>>();
    let chart = plot()
        .w_full()
        .max_w(px(250.0))
        .h(px(250.0))
        .data(Rows::from_columns(
            rows.len(),
            [
                ("desktop".into(), rows.map(|row| row.2[0]).to_vec()),
                ("mobile".into(), rows.map(|row| row.2[1]).to_vec()),
                ("grid".into(), vec![domain; rows.len()]),
            ],
        ))
        .x_scale(Scale::Linear {
            domain: Some([0.0, 100.0]),
            reverse: false,
        })
        .y_scale(Scale::Linear {
            domain: Some([0.0, domain]),
            reverse: false,
        })
        .accessibility_label(title)
        .accessibility_value(move || {
            let row = rows.get(hovered.get()? as usize)?;
            Some(PlotAccessibilityValue {
                text: Some(
                    if paired {
                        format!(
                            "{}, Desktop {}, Mobile {}",
                            row.0,
                            format_value(row.2[0]),
                            format_value(row.2[1])
                        )
                    } else {
                        format!("{}, Desktop {}", row.0, format_value(row.2[0]))
                    }
                    .into(),
                ),
                ..Default::default()
            })
        })
        .on_hover_change(move |index: &Option<u32>| hovered.set(*index))
        .focus_visible(|style| style.ring(px(2.0)).ring_color(theme().ring))
        .tooltip_placement(TooltipPlacement::Pointer)
        .tooltip_offset(px(8.0))
        .tooltip_content(dynamic(move || {
            let row = rows.get(hovered.get()? as usize)?;
            let entries = series
                .iter()
                .take(if paired { 2 } else { 1 })
                .enumerate()
                .map(|(index, series)| ChartTooltipRow::new(series.clone(), row.2[index]))
                .collect();
            let tooltip = ChartTooltipContent::new(row.0, entries);
            Some(
                if paired {
                    tooltip.indicator(ChartIndicator::Line)
                } else {
                    tooltip.hide_label()
                }
                .surface(),
            )
        }))
        .when(example == Radar::FilledCircles, |chart| {
            chart.child(
                arc()
                    .outer_radius(px(95.0))
                    .fill_color(|| series_color(0).opacity(0.18)),
            )
        })
        .when(example == Radar::FilledGrid, |chart| {
            chart.child(
                radial_line()
                    .radius(RowAccessor::key("grid"))
                    .outer_radius(px(95.0))
                    .closed(true)
                    .fill_color(|| series_color(0).opacity(0.18))
                    .stroke_color(AdaptiveColor::TRANSPARENT),
            )
        })
        .when(example != Radar::NoGrid, |chart| {
            chart.child(
                radial_grid()
                    .rings(if example == Radar::CustomGrid {
                        vec![domain]
                    } else {
                        (1..=4).map(|step| domain * f64::from(step) / 4.0).collect()
                    })
                    .outer_radius(px(95.0))
                    .circular(circle)
                    .spokes(spokes)
                    .stroke_width(px(1.0))
                    .stroke_color(|| theme().border),
            )
        })
        .children(marks)
        .child(plot_label().texts(labels));
    manifest_card(
        title,
        "Showing total visitors for the last 6 months",
        "January - June 2024",
        view().items_center().child(chart),
        legend,
    )
    .min_h(move || px(if example == Radar::Dots { 431.0 } else { 447.0 }))
}

#[derive(Clone, Copy, PartialEq, Eq)]
enum Tooltip {
    Default,
    Line,
    NoIndicator,
    CustomLabel,
    LabelFormatter,
    NoLabel,
    Formatter,
    Icons,
    Advanced,
}

pub(super) fn tooltip_examples() -> Vec<View> {
    [
        (
            "Tooltip - Default",
            "Default tooltip with ChartTooltipContent.",
            Tooltip::Default,
        ),
        (
            "Tooltip - Line Indicator",
            "Tooltip with line indicator.",
            Tooltip::Line,
        ),
        (
            "Tooltip - No Indicator",
            "Tooltip with no indicator.",
            Tooltip::NoIndicator,
        ),
        (
            "Tooltip - Custom label",
            "Tooltip with custom label from chartConfig.",
            Tooltip::CustomLabel,
        ),
        (
            "Tooltip - Label Formatter",
            "Tooltip with label formatter.",
            Tooltip::LabelFormatter,
        ),
        (
            "Tooltip - No Label",
            "Tooltip with no label.",
            Tooltip::NoLabel,
        ),
        (
            "Tooltip - Formatter",
            "Tooltip with custom formatter.",
            Tooltip::Formatter,
        ),
        ("Tooltip - Icons", "Tooltip with icons.", Tooltip::Icons),
        (
            "Tooltip - Advanced",
            "Tooltip with custom formatter and total.",
            Tooltip::Advanced,
        ),
    ]
    .into_iter()
    .map(|(title, description, example)| tooltip_example(title, description, example))
    .collect()
}

const ACTIVITIES: [(&str, &str, [f64; 2]); 6] = [
    ("Mon", "July 15", [450.0, 300.0]),
    ("Tue", "July 16", [380.0, 420.0]),
    ("Wed", "July 17", [520.0, 120.0]),
    ("Thu", "July 18", [140.0, 550.0]),
    ("Fri", "July 19", [600.0, 350.0]),
    ("Sat", "July 20", [480.0, 400.0]),
];

fn tooltip_example(title: &'static str, description: &'static str, example: Tooltip) -> View {
    let hovered = signal(None::<u32>);
    let mut band = BandScale::default();
    band.padding_inner = percentage(0.2);
    band.padding_outer = percentage(0.15);
    let mut running_corners = BarCornerRadii::default();
    running_corners.bottom_left = px(4.0);
    running_corners.bottom_right = px(4.0);
    let mut swimming_corners = BarCornerRadii::default();
    swimming_corners.top_left = px(4.0);
    swimming_corners.top_right = px(4.0);
    let chart = plot()
        .w_full()
        .h(|| {
            px(if window().width.0 >= 768.0 {
                172.0
            } else {
                128.0
            })
        })
        .data(Rows::from_columns(
            ACTIVITIES.len(),
            [
                (
                    "running".into(),
                    ACTIVITIES.map(|(_, _, values)| values[0]).to_vec(),
                ),
                (
                    "swimming".into(),
                    ACTIVITIES.map(|(_, _, values)| values[1]).to_vec(),
                ),
            ],
        ))
        .x_scale(Scale::Band(band))
        .y_scale(Scale::Linear {
            domain: Some([0.0, 990.0]),
            reverse: false,
        })
        .accessibility_label(title)
        .accessibility_value(move || {
            let row = ACTIVITIES.get(hovered.get()? as usize)?;
            Some(PlotAccessibilityValue {
                text: Some(
                    format!(
                        "{}, Running {} kcal, Swimming {} kcal",
                        row.1,
                        format_value(row.2[0]),
                        format_value(row.2[1])
                    )
                    .into(),
                ),
                ..Default::default()
            })
        })
        .on_hover_change(move |index: &Option<u32>| hovered.set(*index))
        .focus_visible(|style| style.ring(px(2.0)).ring_color(theme().ring))
        .tooltip_placement(TooltipPlacement::Pointer)
        .tooltip_offset(px(8.0))
        .tooltip_content(dynamic(move || {
            let index = hovered.get()? as usize;
            ACTIVITIES
                .get(index)
                .map(|_| tooltip_surface(example, index))
        }))
        .child(
            plot_axis()
                .ticks(6)
                .format(TickFormat::from_fn(|value, _| {
                    ACTIVITIES
                        .get(value as usize)
                        .map_or_else(SharedString::default, |row| row.0.into())
                }))
                .label_class("pt-2 text-xs text-muted-foreground"),
        )
        .child(
            bar()
                .value(RowAccessor::key("running"))
                .stack("activity")
                .corner_radii(running_corners)
                .fill_color(|| series_color(0)),
        )
        .child(
            bar()
                .value(RowAccessor::key("swimming"))
                .stack("activity")
                .corner_radii(swimming_corners)
                .fill_color(|| series_color(1)),
        );
    card(
        title,
        description,
        view().relative().child(chart).child(when(
            move || hovered.get().is_none(),
            move || {
                view()
                    .style_with(|style| style.absolute().top(px(30.0)).left(px(110.0)))
                    .style_when(
                        || window().width.0 < 768.0,
                        |style| style.top(px(18.0)).left(px(74.0)),
                    )
                    .pointer_events(PointerEvents::None)
                    .accessibility_elements_hidden(true)
                    .child(tooltip_surface(example, 1))
            },
        )),
    )
    .min_h(|| {
        px(if window().width.0 >= 768.0 {
            327.0
        } else {
            283.0
        })
    })
}

fn tooltip_surface(example: Tooltip, index: usize) -> View {
    let (_, date, values) = ACTIVITIES[index];
    if matches!(
        example,
        Tooltip::Formatter | Tooltip::Icons | Tooltip::Advanced
    ) {
        let mut tooltip = view()
            .test_id("chart-tooltip-content")
            .style_with(|style| {
                style
                    .min_w(px(132.0))
                    .px(px(10.0))
                    .py(px(6.0))
                    .gap(px(4.0))
                    .rounded(px(12.0))
                    .border(px(1.0))
                    .border_color(theme().border)
                    .bg(theme().background)
                    .shadow_xl()
            })
            .children(
                ["Running", "Swimming"]
                    .into_iter()
                    .enumerate()
                    .map(|(index, label)| {
                        view()
                            .style_with(|style| style.flex_row().items_center().gap(px(6.0)))
                            .when(example == Tooltip::Advanced, |row| {
                                row.child(view().style_with(move |style| {
                                    style
                                        .size(px(10.0))
                                        .rounded(px(2.0))
                                        .bg(series_color(index))
                                }))
                            })
                            .when(example == Tooltip::Icons, |row| {
                                row.child(activity_icon(index))
                            })
                            .child(
                                text(label)
                                    .text_xs()
                                    .flex_1()
                                    .text_color(|| theme().muted_foreground),
                            )
                            .child(tooltip_number(values[index], example != Tooltip::Icons))
                    }),
            );
        if example == Tooltip::Advanced {
            tooltip = tooltip.child(
                view()
                    .style_with(|style| {
                        style
                            .flex_row()
                            .items_center()
                            .gap(px(8.0))
                            .pt(px(5.0))
                            .mt(px(2.0))
                            .border_t(px(1.0))
                            .border_color(theme().border)
                    })
                    .child(
                        text("Total")
                            .text_xs()
                            .flex_1()
                            .font_weight(FontWeight::MEDIUM),
                    )
                    .child(tooltip_number(values.iter().sum(), true)),
            );
        }
        return tooltip;
    }
    let title = match example {
        Tooltip::CustomLabel => "Activities".into(),
        Tooltip::LabelFormatter => date.into(),
        _ => format!("2024-07-{}", index + 15),
    };
    let indicator = match example {
        Tooltip::Line | Tooltip::CustomLabel => ChartIndicator::Line,
        Tooltip::NoIndicator | Tooltip::NoLabel => ChartIndicator::Hidden,
        _ => ChartIndicator::Dot,
    };
    let tooltip = ChartTooltipContent::new(
        title,
        vec![
            ChartTooltipRow::new(
                ChartSeries::new("running", "Running", || series_color(0)),
                values[0],
            ),
            ChartTooltipRow::new(
                ChartSeries::new("swimming", "Swimming", || series_color(1)),
                values[1],
            ),
        ],
    )
    .indicator(indicator);
    if example == Tooltip::NoLabel {
        tooltip.hide_label().surface()
    } else {
        tooltip.surface()
    }
}

fn tooltip_number(value: f64, suffix: bool) -> View {
    view()
        .style_with(|style| style.flex_row().items_baseline().gap(px(2.0)))
        .child(
            text(format_value(value))
                .text_xs()
                .font_weight(FontWeight::MEDIUM)
                .tabular_nums(),
        )
        .when(suffix, |value| {
            value.child(
                text("kcal")
                    .text_xs()
                    .text_color(|| theme().muted_foreground),
            )
        })
}

fn activity_icon(index: usize) -> CanvasView {
    let path = if index == 0 {
        concat!(
            "M4 16v-2.38C4 11.5 2.97 10.5 3 8c.03-2.72 1.49-6 4.5-6C9.37 2 10 3.8 10 5.5c0 3.11-2 5.66-2 8.68V16a2 2 0 1 1-4 0 ",
            "M20 20v-2.38c0-2.12 1.03-3.12 1-5.62-.03-2.72-1.49-6-4.5-6C14.63 6 14 7.8 14 9.5c0 3.11 2 5.66 2 8.68V20a2 2 0 1 0 4 0 ",
            "M16 17h4 M4 13h4"
        )
    } else {
        "M2 12q2.5 2 5 0t5 0 5 0 5 0 M2 19q2.5 2 5 0t5 0 5 0 5 0 M2 5q2.5 2 5 0t5 0 5 0 5 0"
    };
    canvas(
        Painter::new()
            .scale(10.0 / 24.0, 10.0 / 24.0)
            .stroke_style_from_view(SvgPaint::CurrentColor)
            .line_width(2.0)
            .line_cap(LineCap::Round)
            .line_join(LineJoin::Round)
            .stroke_svg(path),
    )
    .size(px(10.0))
    .text_color(|| theme().muted_foreground)
    .accessibility_elements_hidden(true)
}
