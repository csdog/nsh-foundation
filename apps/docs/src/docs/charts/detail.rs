use components::{
    card::{Card, CardContent},
    chart::{
        ChartConfig, ChartIndicator, ChartLegendContent, ChartSeries, ChartTooltipContent,
        ChartTooltipRow, format_value,
    },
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
    Measurement, PointerType, PressEvent, SvgPaint, TouchEvent, TouchPhase,
    canvas::{LineCap, LineJoin},
    element::{RowAccessor, Rows, StyleRefinement},
    prelude::*,
};

use super::gallery::{self, GalleryExample};
use super::{
    BAR_BAND_PADDING, chart_card_style, chart_column_width, chart_touch_tooltip_offset,
    monthly_values, series_color, trend_icon, wide_chart_grid,
};

const RADAR_PLOT_SIZE: f32 = 250.0;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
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

pub(super) fn radar_examples() -> Vec<GalleryExample> {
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
    .map(|(title, example)| gallery::variant_example!(radar_example, title, Radar, example))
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
    let filled_grid = matches!(example, Radar::FilledCircles | Radar::FilledGrid);
    let domain = match example {
        Radar::Lines => 220.0,
        Radar::FilledCircles | Radar::FilledGrid => 300.0,
        _ => 320.0,
    };
    let hovered = signal(None::<u32>);
    let touched = signal(None::<RadarTouch>);
    let radius = if example == Radar::Labels { 92.0 } else { 96.0 };
    let series = [
        ChartSeries::new("desktop", "Desktop", || series_color(0)),
        ChartSeries::new("mobile", "Mobile", || series_color(1)),
    ];
    let legend = (example == Radar::Legend).then(|| ChartConfig::new(series.clone()));
    let tooltip = move |index: usize| {
        let row = rows.get(index)?;
        let entries = series
            .iter()
            .take(if paired { 2 } else { 1 })
            .enumerate()
            .map(|(index, series)| ChartTooltipRow::new(series.clone(), row.2[index]))
            .collect();
        let content = ChartTooltipContent::new(row.0, entries);
        Some(if paired {
            content.indicator(ChartIndicator::Line)
        } else {
            content.hide_label()
        })
    };
    let marks = (0..if paired { 2 } else { 1 })
        .map(|index| {
            let fill = match (example, index) {
                (Radar::Lines, _) => 0.0,
                (Radar::FilledCircles | Radar::FilledGrid, _) => 0.5,
                (_, 1) => 1.0,
                _ => 0.6,
            };
            radial_line()
                .radius(RowAccessor::key(if index == 0 {
                    "desktop"
                } else {
                    "mobile"
                }))
                .outer_radius(px(radius))
                .closed(true)
                .dot(dots)
                .dot_style(move |style| style.size(px(8.0)).rounded_full().bg(series_color(index)))
                .hover_dot_style(move |style| {
                    style.size(px(8.0)).rounded_full().bg(series_color(index))
                })
                .fill_color(move || series_color(index).opacity(fill))
                .stroke_color(move || {
                    if example == Radar::Lines {
                        series_color(index)
                    } else {
                        AdaptiveColor::TRANSPARENT
                    }
                })
                .stroke_width(px(if example == Radar::Lines { 2.0 } else { 1.5 }))
                .into_element()
        })
        .collect::<Vec<_>>();
    let labels = rows
        .iter()
        .enumerate()
        .flat_map(|(index, row)| {
            let angle = std::f64::consts::TAU * index as f64 / rows.len() as f64;
            let custom = example == Radar::Labels;
            let plot_size = f64::from(RADAR_PLOT_SIZE);
            let label_radius = f64::from(radius) + 8.0;
            let x = 50.0 + label_radius * angle.sin() / plot_size * 100.0;
            let baseline = plot_size / 2.0 - label_radius * angle.cos();
            let top = if custom {
                baseline + if index == 0 { -6.0 } else { 4.0 }
            } else {
                // SVG angle ticks align above the upper vertex, below the lower one, and
                // around their baseline on the sides. PlotText uses the top edge instead.
                let lines = match index {
                    0 => 0.0,
                    3 => 2.0,
                    _ => 1.0,
                };
                baseline - 12.0 + lines * (0.355 * 12.0)
            };
            let y = domain * (1.0 - top / plot_size);
            let align = match index {
                1 | 2 => PlotTextAlign::Left,
                4 | 5 => PlotTextAlign::Right,
                _ => PlotTextAlign::Center,
            };
            let month = PlotText::new(row.0, x, y).align(align).class(if custom {
                "text-xs font-medium text-muted-foreground"
            } else {
                "text-xs text-muted-foreground"
            });
            if custom {
                vec![
                    PlotText::new(
                        format!("{}/{}", format_value(row.2[0]), format_value(row.2[1])),
                        x,
                        y + domain * 17.0 / plot_size,
                    )
                    .align(align)
                    .class("font-medium text-foreground")
                    .style(
                        StyleRefinement::default()
                            .text_size(px(13.0))
                            .line_height(px(17.0)),
                    ),
                    month,
                ]
            } else {
                vec![month]
            }
        })
        .collect::<Vec<_>>();
    let chart = plot()
        .w_full()
        .max_w(px(RADAR_PLOT_SIZE))
        .h(px(RADAR_PLOT_SIZE))
        .data(Rows::from_columns(
            rows.len(),
            [
                ("desktop".into(), rows.map(|row| row.2[0]).to_vec()),
                ("mobile".into(), rows.map(|row| row.2[1]).to_vec()),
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
            let index = touched
                .get()
                .map(|selection| selection.month)
                .or_else(|| hovered.get().map(|index| index as usize))?;
            let row = rows.get(index)?;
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
        .on_hover_change(move |index: &Option<u32>| {
            if index.is_some() {
                touched.set(None);
            }
            hovered.set(*index);
        })
        .focus_visible(|style| style.ring(px(2.0)).ring_color(theme().ring))
        .tooltip_placement(TooltipPlacement::Pointer)
        .tooltip_offset(px(8.0))
        .tooltip_content(dynamic({
            let tooltip = tooltip.clone();
            move || {
                if touched.get().is_some() {
                    return None;
                }
                tooltip(hovered.get()? as usize).map(|content| content.surface())
            }
        }))
        .when(filled_grid, |chart| {
            chart.children((1..=4).rev().map(|step| {
                let ring_radius = px(radius * step as f32 / 4.0);
                let fill_color = || series_color(0).opacity(0.2);
                if circle {
                    arc()
                        .outer_radius(ring_radius)
                        .fill_color(fill_color)
                        .into_element()
                } else {
                    radial_line()
                        .radius(RowAccessor::from_fn(move |_| domain))
                        .outer_radius(ring_radius)
                        .closed(true)
                        .fill_color(fill_color)
                        .stroke_color(AdaptiveColor::TRANSPARENT)
                        .into_element()
                }
            }))
        })
        .when(example != Radar::NoGrid && !filled_grid, |chart| {
            chart.child(
                radial_grid()
                    .rings(if example == Radar::CustomGrid {
                        vec![domain]
                    } else {
                        (1..=4).map(|step| domain * f64::from(step) / 4.0).collect()
                    })
                    .outer_radius(px(radius))
                    .circular(circle)
                    .spokes(spokes)
                    .stroke_width(px(1.0))
                    .stroke_color(|| theme().border),
            )
        })
        .children(marks)
        .child(
            view()
                .absolute()
                .inset_0()
                .overflow_hidden()
                .pointer_events(PointerEvents::None)
                .child(plot_label().texts(labels)),
        );
    let shorter_heading = matches!(example, Radar::Dots | Radar::Legend);
    let heading = detail_heading(title, "Showing total visitors for the last 6 months");
    let body = view()
        .mt(px(if shorter_heading { 24.0 } else { 40.0 }))
        .style_with(|style| {
            if wide_chart_grid() {
                // Center in the rounded frame, independent of the column's fractional origin.
                let frame_width = chart_column_width().0.round();
                let inset = ((frame_width - RADAR_PLOT_SIZE) * 0.5).round();
                style.items_start().ps(px(inset))
            } else {
                style.items_center()
            }
        })
        .child(radar_touch(chart, radius, touched, tooltip));
    let footer = view()
        .style_with(|style| style.items_center().mt(px(24.0)).pb(px(25.0)))
        .child(legend.map(|config| {
            view()
                .translate_y(px(-30.0))
                .child(ChartLegendContent::new(config))
        }))
        .child(
            view()
                .w_full()
                .style_with(|style| style.items_center().gap(px(8.0)))
                .child(
                    view()
                        .style_with(|style| style.flex_row().items_center().gap(px(8.0)))
                        .child(
                            text("Trending up by 5.2% this month")
                                .text_sm()
                                .line_height(px(14.0))
                                .font_weight(FontWeight::MEDIUM),
                        )
                        .child(trend_icon(true, 16.0)),
                )
                .child(
                    text("January - June 2024")
                        .w_full()
                        .text_center()
                        .text_sm()
                        .line_height(px(14.0))
                        .text_color(|| theme().muted_foreground),
                ),
        );
    detail_card(heading.child(body).child(footer))
}

#[derive(Clone, Copy, PartialEq)]
struct RadarTouch {
    month: usize,
    position: Point<Points>,
    frame: Size<Points>,
}

fn radar_touch(
    chart: impl IntoElement,
    radius: f32,
    touched: Signal<Option<RadarTouch>>,
    tooltip: impl Fn(usize) -> Option<ChartTooltipContent> + 'static,
) -> View {
    let anchor = element_ref();
    let measured = stored(None::<Measurement>);
    let revision = stored(0u64);
    let tooltip_size = signal(size(px(0.0), px(0.0)));
    let dismiss = move || {
        revision.replace(revision.get().wrapping_add(1));
        measured.replace(None);
        touched.set(None);
    };
    let select = move |measurement: Measurement, position: Point<Points>| {
        let frame = measurement.frame.size;
        let position = position - measurement.page;
        let horizontal = position.x.0 - frame.width.0 / 2.0;
        let vertical = frame.height.0 / 2.0 - position.y.0;
        if horizontal.hypot(vertical) > radius {
            touched.set(None);
        } else {
            // The first month is at twelve o'clock, with the other months clockwise.
            let angle = horizontal.atan2(vertical).rem_euclid(std::f32::consts::TAU);
            let months = super::MONTHLY.len();
            let month = (angle * months as f32 / std::f32::consts::TAU).round() as usize % months;
            touched.set(Some(RadarTouch {
                month,
                position,
                frame,
            }));
        }
    };

    view()
        .relative()
        .w_full()
        .max_w(px(RADAR_PLOT_SIZE))
        .element_ref(&anchor)
        .on_touch(move |event: &TouchEvent| {
            let [finger] = event.points.as_slice() else {
                return dismiss();
            };
            if !finger.changed || finger.pointer_type != PointerType::Touch {
                return;
            }
            if event.phase == TouchPhase::Cancel {
                return dismiss();
            }
            if event.phase == TouchPhase::Start {
                measured.replace(None);
            }
            let position = finger.page;
            if let Some(measurement) = measured.get() {
                return select(measurement, position);
            }
            let id = revision.get().wrapping_add(1);
            revision.replace(id);
            let measurement = anchor.measure();
            spawn(async move {
                if let Some(measurement) = measurement.await
                    && revision.get() == id
                {
                    measured.replace(Some(measurement));
                    select(measurement, position);
                }
            });
        })
        .child(chart)
        .child(when(
            move || touched.get().is_some(),
            move || {
                overlay()
                    .anchor(&anchor)
                    .size(px(0.0))
                    .pointer_events(PointerEvents::None)
                    .on_press_outside(move |_: &Point<Points>| dismiss())
                    .on_cancel(dismiss)
            },
        ))
        .child(dynamic(move || {
            let selection = touched.get()?;
            Some(
                view()
                    .absolute()
                    .left(move || {
                        chart_touch_tooltip_offset(
                            selection.position.x.0,
                            tooltip_size.get().width.0,
                            selection.frame.width.0,
                        )
                    })
                    .top(move || {
                        chart_touch_tooltip_offset(
                            selection.position.y.0,
                            tooltip_size.get().height.0,
                            selection.frame.height.0,
                        )
                    })
                    .on_layout(move |bounds: &Bounds<Points>| tooltip_size.set(bounds.size))
                    .pointer_events(PointerEvents::None)
                    .accessibility_elements_hidden(true)
                    .child(tooltip(selection.month)?),
            )
        }))
}

fn detail_heading(title: &'static str, description: &'static str) -> View {
    view().child(
        view()
            .style_with(|style| style.pt(px(25.0)).px(px(25.0)).gap(px(8.0)))
            .child(
                text(title)
                    .role(AccessibilityRole::Header)
                    .text_base()
                    .line_height(px(16.0))
                    .font_weight(FontWeight::SEMIBOLD)
                    .text_color(AdaptiveColor::new(rgb(0x000000), rgb(0xfafafa)))
                    .translate_y(px(-1.0)),
            )
            .child(
                text(description)
                    .test_id("chart-detail-description")
                    .text_sm()
                    .line_height(px(20.0))
                    .text_color(|| theme().muted_foreground),
            ),
    )
}

fn detail_card(body: impl IntoElement) -> View {
    Card::new()
        .spacing(0.0)
        .content(CardContent::new(
            view().font_family("Foundation Preview 11").child(body),
        ))
        .surface()
        .style_with(chart_card_style)
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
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

pub(super) fn tooltip_examples() -> Vec<GalleryExample> {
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
    .map(|(title, description, example)| {
        GalleryExample::new(
            title,
            format!("tooltip_example({title:?}, {description:?}, Tooltip::{example:?})"),
            tooltip_example(title, description, example),
        )
    })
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
    let tapped = signal(None::<(usize, Points)>);
    let show_initial_tooltip = signal(true);
    let plot_anchor = element_ref();
    let plot_size = signal(Size::<Points>::default());
    let tooltip_size = signal(Size::<Points>::default());
    let plot_inset = 5.0;
    let available_bar_width =
        move || plot_size.get().width.0 / ACTIVITIES.len() as f32 * (1.0 - BAR_BAND_PADDING);
    let mut running_corners = BarCornerRadii::default();
    running_corners.bottom_left = px(4.0);
    running_corners.bottom_right = px(4.0);
    let mut swimming_corners = BarCornerRadii::default();
    swimming_corners.top_left = px(4.0);
    swimming_corners.top_right = px(4.0);
    let chart = plot()
        .w_full()
        .h_full()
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
        .x_scale(move || {
            let mut band = BandScale::default();
            band.padding_inner = percentage(BAR_BAND_PADDING);
            band.padding_outer = percentage(BAR_BAND_PADDING / 2.0);
            let width = available_bar_width().floor();
            band.max_band_width = (width >= 1.0).then_some(px(width));
            Scale::Band(band)
        })
        .y_scale(Scale::Linear {
            domain: Some([0.0, 1000.0]),
            reverse: false,
        })
        .accessibility_label(title)
        .accessibility_value(move || {
            let index = hovered
                .get()
                .map(|index| index as usize)
                .or_else(|| tapped.get().map(|(index, _)| index))?;
            let row = ACTIVITIES.get(index)?;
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
        .on_hover_change(move |index: &Option<u32>| {
            if index.is_some() {
                tapped.set(None);
            }
            hovered.set(*index);
        })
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
                .label_class("pt-[13px] text-xs text-center text-[#666666]"),
        )
        .child(
            view()
                .absolute()
                .inset(px(0.0))
                .pointer_events(PointerEvents::None)
                // The reference rounds down the stacked column width while
                // keeping the leading inset of each band fixed.
                .translate_x(move || {
                    let width = available_bar_width();
                    px(if width >= 1.0 {
                        -width.fract() / 2.0
                    } else {
                        0.0
                    })
                })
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
                ),
        );
    // Use the card's content width, including when a standalone preview
    // is narrower than the browser. Reserve the axis inside the 16:9 plot.
    let preview = view()
        .relative()
        .mt(px(24.0))
        .mx(px(25.0))
        .mb(px(25.0))
        .aspect_ratio(16.0 / 9.0)
        .child(
            view()
                .size_full()
                .px(px(plot_inset))
                .pt(px(plot_inset))
                .pb(px(35.0))
                .child(
                    view()
                        .size_full()
                        .relative()
                        .focusable(false)
                        .element_ref(&plot_anchor)
                        .on_layout(move |bounds: &Bounds<Points>| plot_size.set(bounds.size))
                        .on_press(move |event: &PressEvent| {
                            let width = plot_size.get_untracked().width.0;
                            let x = event.position.x.0;
                            if event.clicks == 0
                                || hovered.get_untracked().is_some()
                                || !(0.0..width).contains(&x)
                            {
                                return;
                            }
                            // The outside padding is half the inside padding, so each band
                            // is centered in one equal interval of the plot.
                            let band_width = width / ACTIVITIES.len() as f32;
                            let index = ((x / band_width) as usize).min(ACTIVITIES.len() - 1);
                            show_initial_tooltip.set(false);
                            tapped.set(Some((index, event.position.y)));
                        })
                        .child(chart)
                        .child(when(
                            move || tapped.get().is_some(),
                            move || {
                                overlay()
                                    .anchor(&plot_anchor)
                                    .size(px(0.0))
                                    .pointer_events(PointerEvents::None)
                                    .accessibility_elements_hidden(true)
                                    .on_press_outside(move |_: &Point<Points>| tapped.set(None))
                            },
                        ))
                        .child(when(
                            move || tapped.get().is_some(),
                            || {
                                view()
                                    .style_with(|style| {
                                        style
                                            .absolute()
                                            .left(px(4.0))
                                            .right(px(4.0))
                                            .top(px(5.0))
                                            .bottom(px(-1.0))
                                            .rounded(px(3.0))
                                            .border(px(2.0))
                                            .border_color(theme().ring.opacity(0.5))
                                    })
                                    .pointer_events(PointerEvents::None)
                                    .accessibility_elements_hidden(true)
                            },
                        ))
                        .child(dynamic(move || {
                            let (index, press_y) = tapped.get()?;
                            let offset = 10.0;
                            Some(
                                view()
                                    .absolute()
                                    .top(move || {
                                        let below = press_y.0 + offset;
                                        let height = tooltip_size.get().height.0;
                                        if below + height <= plot_size.get().height.0 {
                                            px(below)
                                        } else {
                                            px((press_y.0 - height - offset).max(0.0))
                                        }
                                    })
                                    .left(move || {
                                        let plot_width = plot_size.get().width.0;
                                        let anchor = (index as f32 + 0.5) * plot_width
                                            / ACTIVITIES.len() as f32;
                                        let right = anchor + offset;
                                        let width = tooltip_size.get().width.0;
                                        if right + width <= plot_width {
                                            px(right)
                                        } else {
                                            px((anchor - width - offset).max(0.0))
                                        }
                                    })
                                    .on_layout(move |bounds: &Bounds<Points>| {
                                        tooltip_size.set(bounds.size)
                                    })
                                    .pointer_events(PointerEvents::None)
                                    .accessibility_elements_hidden(true)
                                    .child(tooltip_surface(example, index)),
                            )
                        })),
                ),
        )
        .child(when(
            move || {
                show_initial_tooltip.get()
                    && hovered.get().is_none()
                    && plot_size.get().width.0 > 0.0
            },
            move || {
                let (wide, narrow) = match example {
                    Tooltip::NoLabel | Tooltip::Icons => (116.5, 30.5),
                    Tooltip::Formatter => (116.5, 22.5),
                    Tooltip::Advanced => (7.5, 5.0),
                    _ => (30.5, 8.5),
                };
                view()
                    .absolute()
                    .top(px(0.0))
                    .left(px(0.0))
                    // Retain the fractional preview position on the Web.
                    .translate_x(move || {
                        px((plot_size.get().width.0 + 2.0 * plot_inset) * 0.25 + 12.5)
                    })
                    .translate_y(move || {
                        // Interpolate between compact and full plot heights.
                        let progress = ((plot_size.get().height.0 - 124.0) / 44.0).clamp(0.0, 1.0);
                        px(narrow + (wide - narrow) * progress)
                    })
                    .pointer_events(PointerEvents::None)
                    .accessibility_elements_hidden(true)
                    .child(tooltip_surface(example, 1))
            },
        ));
    detail_card(detail_heading(title, description).child(preview))
}

fn tooltip_surface(example: Tooltip, index: usize) -> View {
    let (_, date, values) = ACTIVITIES[index];
    if matches!(
        example,
        Tooltip::Formatter | Tooltip::Icons | Tooltip::Advanced
    ) {
        let advanced = example == Tooltip::Advanced;
        let with_icons = example == Tooltip::Icons;
        let line_height = if with_icons { 12.0 } else { 16.0 };
        let mut tooltip = view()
            .test_id("chart-tooltip-content")
            .style_with(move |style| {
                style
                    .min_w(px(match example {
                        Tooltip::Advanced => 180.0,
                        Tooltip::Formatter => 152.0,
                        _ => 128.0,
                    }))
                    .px(px(10.0))
                    .py(px(6.0))
                    .gap(px(6.0))
                    .rounded(px(12.0))
                    .border(px(1.0))
                    .border_color(theme().border.opacity(0.5))
                    .bg(theme().background)
                    .shadow_xl()
            })
            .children(
                ["Running", "Swimming"]
                    .into_iter()
                    .enumerate()
                    .map(|(index, label)| {
                        view()
                            .style_with(|style| style.flex_row().items_center().gap(px(8.0)))
                            .when(advanced, |row| {
                                row.child(view().style_with(move |style| {
                                    style
                                        .size(px(10.0))
                                        .rounded(px(2.0))
                                        .bg(series_color(index))
                                }))
                            })
                            .when(with_icons, |row| row.child(activity_icon(index)))
                            .child(
                                text(label)
                                    .text_xs()
                                    .line_height(px(line_height))
                                    .flex_1()
                                    .text_color(move || {
                                        if advanced {
                                            theme().foreground
                                        } else {
                                            theme().muted_foreground
                                        }
                                    }),
                            )
                            .child(tooltip_number(values[index], !with_icons, line_height))
                    }),
            );
        if advanced {
            tooltip = tooltip.child(
                view()
                    .style_with(|style| {
                        style
                            .flex_row()
                            .items_center()
                            .gap(px(8.0))
                            .pt(px(6.0))
                            .mt(px(8.0))
                            .border_t(px(1.0))
                            .border_color(theme().border)
                    })
                    .child(
                        text("Total")
                            .text_xs()
                            .line_height(px(line_height))
                            .flex_1()
                            .font_weight(FontWeight::MEDIUM),
                    )
                    .child(tooltip_number(values.iter().sum(), true, line_height)),
            );
        }
        return tooltip;
    }
    let title = match example {
        Tooltip::CustomLabel => "Activities".into(),
        Tooltip::LabelFormatter => format!("{date}, 2024"),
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
    .value_font_family(TOOLTIP_MONO)
    .indicator(indicator);
    if example == Tooltip::NoLabel {
        tooltip.hide_label().surface()
    } else {
        tooltip.surface()
    }
}

// The gallery registers Geist Mono alongside Geist Sans.
const TOOLTIP_MONO: &str = "Foundation Preview 12";

fn tooltip_number(value: f64, suffix: bool, line_height: f32) -> View {
    view()
        .style_with(|style| style.flex_row().items_baseline().gap(px(2.0)))
        .child(
            text(format_value(value))
                .text_xs()
                .line_height(px(line_height))
                .font_family(TOOLTIP_MONO)
                .font_weight(FontWeight::MEDIUM)
                .tabular_nums(),
        )
        .when(suffix, |value| {
            value.child(
                text("kcal")
                    .text_xs()
                    .line_height(px(line_height))
                    .font_family(TOOLTIP_MONO)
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
