use components::{
    button::{Button, ButtonSize, ButtonVariant, button},
    card::{Card, CardContent},
    chart::{
        ChartConfig, ChartContainer, ChartIndicator, ChartKind, ChartPlotOptions, ChartRow,
        ChartSeries, ChartTooltipContent, ChartTooltipRow, LineInterpolation, format_value,
        natural_control_points,
    },
    select::{Select, SelectContent, SelectItem, SelectTrigger, SelectValue},
};
use nsh_base::{
    plot::{
        AreaY0, AxisLabelStyle, AxisPlacement, BandScale, BarCornerRadii, ColorScale, Curve,
        DotRadius, OrdinalScale, PlotAccessibilityValue, PlotText, PlotTextAlign, Scale,
        TickFormat, TooltipPlacement, arc, area, bar, dot, grid, line, pie, plot, plot_axis,
        plot_label, radial_grid,
    },
    theme,
};
use nsh_core::{
    AccessibilityCurrent, AccessibilityState, Checked, Measurement, PointerType, RevealOptions,
    ScrollAlignment, SvgPaint, TouchEvent, TouchPhase, WebElement,
    canvas::{CanvasTextAlign, CanvasTextBaseline, LineCap, LineJoin},
    element::{RowAccessor, RowText, Rows, Style, StyleRefinement, round_to_nearest_pixel},
    keyboard::KeyCapture,
    keymap::Keystroke,
    platform::Os,
    prelude::*,
};

mod gallery;
use gallery::GalleryExample;
mod detail;

pub(super) const CHARTS_PATH: &str = "/charts/area";

const WIDE_CHART_BREAKPOINT: f32 = 1280.0;
const TABLET_CHART_BREAKPOINT: f32 = 768.0;
const THREE_COLUMN_CHART_BREAKPOINT: f32 = 1024.0;
const WIDE_CHART_MAX_WIDTH: f32 = 1416.0;
const WIDE_CHART_PADDING: f32 = 40.0;
const WIDE_CHART_GAP: f32 = 40.0;
const TABLET_CHART_GAP: f32 = 24.0;
const WIDE_CHART_ROW: f32 = 504.0;
const CHART_HEADING_SPACE: f32 = 44.0;
const CHART_TOOLBAR_SPACE: f32 = 34.0;
const WIDE_CHART_SLOTS: usize = 12;
pub(super) const CHART_FONT: &str = "Foundation Preview 11";

const CHART_INK: AdaptiveColor = AdaptiveColor::rgb(0x000000, 0xfafafa);
const TREND_LABEL: &str = "Trending up by 5.2% this month";

fn chart_card_style(style: StyleRefinement) -> StyleRefinement {
    style
        .rounded(px(14.0))
        .shadow_none()
        .ring_inset()
        .ring_color(|| theme().border)
}

fn wide_chart_grid() -> bool {
    window().width.0 >= WIDE_CHART_BREAKPOINT
}

fn tablet_chart_grid() -> bool {
    (TABLET_CHART_BREAKPOINT..WIDE_CHART_BREAKPOINT).contains(&window().width.0)
}

fn chart_column_width() -> Points {
    let width = window().width.0.min(1440.0);
    if wide_chart_grid() {
        px((width.min(WIDE_CHART_MAX_WIDTH) - (WIDE_CHART_PADDING + WIDE_CHART_GAP) * 2.0) / 3.0)
    } else if width >= THREE_COLUMN_CHART_BREAKPOINT {
        px((width - (WIDE_CHART_PADDING + TABLET_CHART_GAP) * 2.0) / 3.0)
    } else if width >= TABLET_CHART_BREAKPOINT {
        px((width - TABLET_CHART_GAP * 3.0) / 2.0)
    } else {
        px((width - 48.0).max(0.0))
    }
}

// The reference embeds each chart in a separate iframe. Its children are
// positioned relative to a snapped origin, even when the grid track begins
// between pixels. Keep the track fractional and snap only its inner surface.
fn chart_surface_inset(index: usize) -> Points {
    if !wide_chart_grid() {
        return px(0.0);
    }
    let gutter = (window().width.0 - WIDE_CHART_MAX_WIDTH).max(0.0) / 2.0;
    let left = gutter
        + WIDE_CHART_PADDING
        + (index % 3) as f32 * (chart_column_width().0 + WIDE_CHART_GAP);
    round_to_nearest_pixel(px(left)) - px(left)
}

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

#[derive(Clone, Copy, PartialEq, Eq)]
pub(crate) struct Preview {
    pub(super) category: Category,
    pub(super) appearance: Option<Appearance>,
    index: usize,
    width: Option<u16>,
}

impl Preview {
    pub(super) fn route_key(self) -> String {
        format!(
            "{}-{}-{:?}-{:?}",
            self.category.path(),
            self.index,
            self.width,
            self.appearance
        )
    }

    pub(super) fn from_query(category: Category, query: &str) -> Option<Self> {
        let parameters = url::form_urlencoded::parse(query.as_bytes());
        let get = |name| {
            parameters
                .clone()
                .find_map(|(key, value)| (key == name).then_some(value))
        };
        let index = get("preview")?.parse::<usize>().ok()?.checked_sub(1)?;
        let count = match category {
            Category::Area | Category::Bar | Category::Line => 10,
            Category::Pie => 11,
            Category::Radar => 12,
            Category::Radial => 6,
            Category::Tooltip => 9,
        };
        if index >= count {
            return None;
        }
        let appearance = match get("theme").as_deref() {
            Some("light") => Some(Appearance::Light),
            Some("dark") => Some(Appearance::Dark),
            _ => None,
        };
        let width = get("width")
            .and_then(|value| value.parse().ok())
            .filter(|width| *width > 0);
        Some(Self {
            category,
            appearance,
            index,
            width,
        })
    }
}

pub(super) fn preview(fixture: Preview) -> View {
    let (featured, cards) = chart_examples(fixture.category);
    let chart = featured.into_iter().chain(cards).nth(fixture.index);
    view().flex_1().min_h(px(0.0)).child(
        scroll().flex_1().scrollbar(false).child(
            view()
                .test_id("chart-standalone-preview")
                .bg(|| theme().background)
                .w(move || {
                    let viewport = window().width.0;
                    px(fixture
                        .width
                        .map_or(viewport, |width| f32::from(width).min(viewport)))
                })
                .child(chart.map(GalleryExample::into_chart)),
        ),
    )
}

pub(super) fn page(
    category: impl Fn() -> Category + Copy + 'static,
    navigate: impl Fn(Category) + Copy + 'static,
    docs: impl Fn() + 'static,
    trace: impl Fn() + 'static,
) -> View {
    let categories = element_ref();
    view().flex_1().min_h(px(0.0)).test_id("charts-page").child(
        scroll().flex_1().w_full().scrollbar(false).child(
            view()
                .w_full()
                .items_center()
                .child(
                    view()
                        .w_full()
                        .max_w(px(1440.0))
                        .px(px(24.0))
                        .pb(px(12.0))
                        .gap(px(16.0))
                        // Tablet wrappers start ten points below the reference toolbar top.
                        .style_when(tablet_chart_grid, |style| style.pb(px(14.0)))
                        .style_when(
                            || window().width.0 >= THREE_COLUMN_CHART_BREAKPOINT,
                            |style| style.px(px(WIDE_CHART_PADDING)),
                        )
                        .style_when(wide_chart_grid, |style| {
                            style
                                .max_w(px(WIDE_CHART_MAX_WIDTH))
                                .px(px(WIDE_CHART_PADDING))
                                // The last row's toolbar extends past the grid's measured box.
                                .pb(move || {
                                    let space = match category() {
                                        Category::Pie | Category::Radar | Category::Radial => 24.0,
                                        _ => 23.0,
                                    };
                                    px(CHART_TOOLBAR_SPACE + space)
                                })
                        })
                        .child(hero(categories, docs, trace))
                        .child(
                            view()
                                .element_ref(&categories)
                                .role(AccessibilityRole::Navigation)
                                .label("Chart categories")
                                .test_id("chart-categories")
                                .mb(px(CHART_HEADING_SPACE - CHART_TOOLBAR_SPACE))
                                .child(
                                    scroll()
                                        .horizontal()
                                        .scrollbar(false)
                                        .w_full()
                                        .h(px(28.0))
                                        .child(view().flex_row().children(
                                            Category::ALL.into_iter().map(|option| {
                                                category_link(category, navigate, option)
                                            }),
                                        )),
                                ),
                        )
                        .child(dynamic(move || examples(category()))),
                )
                .child(charts_footer()),
        ),
    )
}

fn charts_footer() -> View {
    view()
        .web_element(WebElement::Footer)
        .test_id("charts-footer")
        .w_full()
        .min_h(|| px(if wide_chart_grid() { 96.0 } else { 56.0 }))
        .px(px(20.0))
        .py(px(4.0))
        .justify_center()
        .child(super::project_credits())
}

fn chart_hero_button(label: &'static str, variant: ButtonVariant) -> Button {
    Button::new(label)
        .variant(variant)
        .radius(999.0)
        .style_with(move |style| {
            let style = style
                .h(px(33.0))
                .px(px(10.5))
                .font_family(CHART_FONT)
                .text_sm()
                .font_weight(FontWeight::MEDIUM);
            if variant == ButtonVariant::Default {
                style
                    .bg(CHART_INK)
                    .text_color(AdaptiveColor::new(rgb(0xfafafa), rgb(0x000000)))
            } else {
                style
            }
        })
}

fn hero(categories: ElementRef, docs: impl Fn() + 'static, trace: impl Fn() + 'static) -> View {
    const ANNOUNCEMENT: &str = "Trace, Code Block and AI Elements";
    const DESCRIPTION: &str =
        "A collection of ready-to-use chart components built with Native Shell.";
    const EXAMPLES: &str =
        "From basic charts to rich data displays, copy\u{a0}and\u{a0}paste into your apps.";
    let compact = || window().width.0 < TABLET_CHART_BREAKPOINT;
    let small_tablet = || window().width.0 < THREE_COLUMN_CHART_BREAKPOINT;
    view()
        .test_id("charts-hero")
        .items_center()
        .text_color(CHART_INK)
        .pt(move || {
            px(if compact() {
                30.0
            } else if small_tablet() {
                62.0
            } else {
                86.0
            })
        })
        .pb(move || {
            px(if compact() {
                32.0
            } else if small_tablet() {
                64.0
            } else {
                80.0
            })
        })
        .gap(|| px(if wide_chart_grid() { 16.0 } else { 8.0 }))
        .child(
            button()
                .accessibility_label(ANNOUNCEMENT)
                .variant(ButtonVariant::Secondary)
                .radius(999.0)
                .child(text(ANNOUNCEMENT).text_xs().font_weight(FontWeight::MEDIUM))
                .icon_end(
                    canvas(
                        Painter::new()
                            .stroke_style_from_view(SvgPaint::CurrentColor)
                            .line_width(1.0)
                            .line_cap(LineCap::Round)
                            .line_join(LineJoin::Round)
                            .stroke_svg("M2.5 6h7M6 2.5 9.5 6 6 9.5"),
                    )
                    .size(px(12.0)),
                )
                .style_with(|style| {
                    style
                        .h(px(22.0))
                        .px(px(8.0))
                        .gap(px(4.0))
                        .border(px(0.0))
                        .font_family(CHART_FONT)
                })
                .on_press(trace)
                .role(AccessibilityRole::Link),
        )
        .child(
            text(move || {
                if compact() {
                    "Beautiful\nCharts & Graphs"
                } else {
                    "Beautiful Charts & Graphs"
                }
            })
            .role(AccessibilityRole::Header)
            .font_family(CHART_FONT)
            .font_weight(FontWeight::SEMIBOLD)
            .text_center()
            .text_size(|| px(if wide_chart_grid() { 48.0 } else { 30.0 }))
            .line_height(move || {
                px(if wide_chart_grid() {
                    // Keep the gallery origin pixel-aligned, like each embedded chart viewport.
                    (48.0_f32 * 1.1).round()
                } else if small_tablet() {
                    36.0
                } else {
                    33.0
                })
            })
            .style_when(compact, |style| style.translate_y(px(-1.0)))
            .letter_spacing(|| px(if wide_chart_grid() { -2.4 } else { -0.75 })),
        )
        .child(
            text(move || {
                let separation = if compact() { " " } else { "\n" };
                format!("{DESCRIPTION}{separation}{EXAMPLES}")
            })
            .w_full()
            .max_w(px(896.0))
            .translate_y(px(-1.0))
            .style_when(compact, |style| style.px(px(8.0)))
            .min_h(move || px(if compact() { 96.0 } else { 56.0 }))
            .font_family(CHART_FONT)
            .text_center()
            .text_size(move || px(if compact() { 16.0 } else { 18.0 }))
            .line_height(move || px(if compact() { 24.0 } else { 28.0 })),
        )
        .child(
            view()
                .mt(px(8.0))
                .pt(px(1.0))
                .pb(px(2.0))
                .flex_row()
                .items_center()
                .gap(px(10.0))
                .child(
                    chart_hero_button("Browse Charts", ButtonVariant::Default).on_press(
                        move || {
                            categories.reveal(
                                RevealOptions::default()
                                    .vertical(ScrollAlignment::Start)
                                    .animated(!reduce_motion()),
                            );
                        },
                    ),
                )
                .child(
                    chart_hero_button("Documentation", ButtonVariant::Secondary)
                        .on_press(docs)
                        .role(AccessibilityRole::Link),
                ),
        )
}

fn category_link(
    category: impl Fn() -> Category + Copy + 'static,
    navigate: impl Fn(Category) + 'static,
    option: Category,
) -> View {
    button()
        .accessibility_label(option.label())
        .child(
            text(option.label())
                .translate_y(px(-1.0))
                .text_base()
                .font_weight(FontWeight::MEDIUM)
                .whitespace_nowrap(),
        )
        .size(ButtonSize::Small)
        .variant(ButtonVariant::Ghost)
        .on_press(move || navigate(option))
        .role(AccessibilityRole::Link)
        .accessibility_state(move || AccessibilityState {
            current: (category() == option).then_some(AccessibilityCurrent::Page),
            ..Default::default()
        })
        .style_with(move |style| {
            style
                .h(px(28.0))
                .px(px(16.0))
                .flex_shrink_0()
                .border(px(0.0))
                .font_family(CHART_FONT)
                .text_color(if category() == option {
                    CHART_INK
                } else {
                    theme().muted_foreground
                })
        })
}

fn chart_examples(category: Category) -> (Option<GalleryExample>, Vec<GalleryExample>) {
    match category {
        Category::Area => (
            Some(GalleryExample::new(
                "Area Chart - Interactive",
                "interactive_area()".into(),
                interactive_area(),
            )),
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
            .map(|(title, example)| {
                gallery::variant_example!(area_example, title, AreaSpec, example)
            })
            .collect(),
        ),
        Category::Bar => (
            Some(gallery::daily_example(
                "Bar Chart - Interactive",
                "Daily page views",
                ChartKind::Bar,
            )),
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
            .map(|(title, example)| gallery::variant_example!(bar_example, title, BarSpec, example))
            .collect(),
        ),
        Category::Line => (
            Some(gallery::daily_example(
                "Line Chart - Interactive",
                "Line Chart - Interactive",
                ChartKind::Line,
            )),
            [
                ("Line Chart", LineSpec::Natural),
                ("Line Chart - Linear", LineSpec::Linear),
                ("Line Chart - Step", LineSpec::Step),
                ("Line Chart - Multiple", LineSpec::Multiple),
                ("Line Chart - Dots", LineSpec::Dots),
                ("Line Chart - Custom Dots", LineSpec::CustomDots),
                ("Line Chart - Dots Colors", LineSpec::ColorDots),
                ("Line Chart - Label", LineSpec::Label),
                ("Line Chart - Custom Label", LineSpec::CustomLabel),
            ]
            .into_iter()
            .map(|(title, example)| {
                gallery::variant_example!(line_example, title, LineSpec, example)
            })
            .collect(),
        ),
        Category::Pie => (
            None,
            [
                ("Pie Chart", PieSpec::Simple),
                ("Pie Chart - Separator None", PieSpec::NoSeparator),
                ("Pie Chart - Label", PieSpec::Label),
                ("Pie Chart - Custom Label", PieSpec::CustomLabel),
                ("Pie Chart - Label List", PieSpec::LabelList),
                ("Pie Chart - Legend", PieSpec::Legend),
                ("Pie Chart - Donut", PieSpec::Donut),
                ("Pie Chart - Donut Active", PieSpec::Active),
                ("Pie Chart - Donut with Text", PieSpec::CenterText),
                ("Pie Chart - Stacked", PieSpec::Stacked),
                ("Pie Chart - Interactive", PieSpec::Interactive),
            ]
            .into_iter()
            .map(|(title, example)| gallery::variant_example!(pie_example, title, PieSpec, example))
            .collect(),
        ),
        Category::Radar => (None, detail::radar_examples()),
        Category::Radial => (
            None,
            [
                ("Radial Chart", RadialSpec::Simple),
                ("Radial Chart - Label", RadialSpec::Label),
                ("Radial Chart - Grid", RadialSpec::Grid),
                ("Radial Chart - Text", RadialSpec::Text),
                ("Radial Chart - Shape", RadialSpec::Shape),
                ("Radial Chart - Stacked", RadialSpec::Stacked),
            ]
            .into_iter()
            .map(|(title, example)| {
                gallery::variant_example!(radial_example, title, RadialSpec, example)
            })
            .collect(),
        ),
        Category::Tooltip => (None, detail::tooltip_examples()),
    }
}

fn examples(category: Category) -> View {
    let (featured, cards) = chart_examples(category);
    let used_slots = cards.len() + usize::from(featured.is_some());
    let filled_in_last_row = cards.len() % 3;
    let empty_in_last_row = (3 - filled_in_last_row) % 3;
    view()
        .test_id("chart-examples")
        .gap(px(17.0))
        .child(featured.map(|chart| {
            view()
                .min_h(|| px(if tablet_chart_grid() { 511.0 } else { 527.0 }))
                .child(chart.surface(category).mb(px(-CHART_TOOLBAR_SPACE)))
        }))
        .child(
            view()
                .flex_row()
                .flex_wrap()
                .gap(px(38.0))
                .style_when(tablet_chart_grid, |style| style.gap(px(TABLET_CHART_GAP)))
                .style_when(wide_chart_grid, |style| {
                    style.gap(px(WIDE_CHART_GAP)).mt(px(-CHART_HEADING_SPACE))
                })
                .children(cards.into_iter().enumerate().map(move |(index, chart)| {
                    view()
                        .w(chart_column_width)
                        .min_w(px(0.0))
                        .min_h(|| {
                            px(if tablet_chart_grid() {
                                WIDE_CHART_ROW
                            } else {
                                506.0
                            })
                        })
                        .style_when(wide_chart_grid, |style| {
                            style.min_h(px(WIDE_CHART_ROW)).pt(px(CHART_HEADING_SPACE))
                        })
                        // Keep fractional tracks for wrapping, but give the chart the same
                        // whole-pixel viewport as its standalone iframe. A 418⅔px track
                        // otherwise rounds its 16:9 plot down and lifts the entire footer.
                        .child(
                            chart
                                .surface(category)
                                .ml(move || chart_surface_inset(index))
                                .w(|| px(chart_column_width().0.round()))
                                .mb(px(-CHART_TOOLBAR_SPACE)),
                        )
                }))
                .children(
                    (used_slots..WIDE_CHART_SLOTS)
                        .enumerate()
                        .map(|(index, _)| {
                            when(wide_chart_grid, move || {
                                view()
                                    .test_id("chart-empty-slot")
                                    .accessibility_elements_hidden(true)
                                    .w(chart_column_width)
                                    .mt(px(CHART_TOOLBAR_SPACE))
                                    .mb(px(-CHART_TOOLBAR_SPACE))
                                    .h(move || {
                                        if index < empty_in_last_row {
                                            px(WIDE_CHART_ROW)
                                        } else {
                                            chart_column_width()
                                        }
                                    })
                                    .flex_shrink_0()
                                    .rounded(px(8.0))
                                    .border(px(1.0))
                                    .border_dashed()
                                    .border_color(|| theme().border)
                            })
                        }),
                ),
        )
}

const MONTHLY: [(&str, &str, f64, f64); 6] = [
    ("January", "Jan", 186.0, 80.0),
    ("February", "Feb", 305.0, 200.0),
    ("March", "Mar", 237.0, 120.0),
    ("April", "Apr", 73.0, 190.0),
    ("May", "May", 209.0, 130.0),
    ("June", "Jun", 214.0, 140.0),
];

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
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

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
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
    resolved_series_color(index).into()
}

fn resolved_series_color(index: usize) -> Hsla {
    rgb([0x8ec5ff, 0x2b7fff, 0x155dfc, 0x1447e6, 0x193cb8][index]).into()
}

struct ChartShape {
    bar: Option<BarSpec>,
    continuous_x: bool,
    horizontal: bool,
    grid_ticks: Option<Reactive<Vec<f64>>>,
    touch_selection: Option<Signal<Option<AreaTouchSelection>>>,
    row_labels: bool,
    series_labels: &'static [&'static str],
    bounds: [f64; 2],
    indicator: ChartIndicator,
    icons: bool,
    palette: Option<OrdinalScale>,
}

fn detailed_chart<L: Into<SharedString>>(
    title: &'static str,
    rows: Vec<(L, L, [f64; 3])>,
    series: Vec<ChartSeries>,
    shape: ChartShape,
    marks: Vec<AnyElement>,
) -> impl IntoElement {
    let rows = rows
        .into_iter()
        .map(|(label, tick, values)| (label.into(), tick.into(), values))
        .collect();
    detailed_chart_rows(
        title,
        Reactive::Static(std::rc::Rc::new(rows)),
        series,
        shape,
        marks,
    )
}

type ChartRows = std::rc::Rc<Vec<(SharedString, SharedString, [f64; 3])>>;

fn detailed_chart_rows(
    title: &'static str,
    rows: Reactive<ChartRows>,
    series: Vec<ChartSeries>,
    shape: ChartShape,
    marks: Vec<AnyElement>,
) -> impl IntoElement {
    let interactive_range = matches!(&rows, Reactive::Bound(_));
    let hovered = signal(None::<u32>);
    let dismissed = signal(false);
    let accessibility_rows = rows.clone();
    let tick_rows = rows.clone();
    let tooltip_rows = rows.clone();
    let series_count = series.len();
    // The mixed horizontal chart uses the continuous band width so its
    // five category labels and bars share the same centers.
    let band_step = shape
        .bar
        .filter(|example| *example != BarSpec::Mixed)
        .map(|_| signal(0.0_f32));
    let row_count = band_step.map_or(1.0, |_| rows.get().len().max(1) as f32);
    let axis_labels = TickFormat::from_fn(move |value, _| {
        tick_rows
            .get()
            .get(value as usize)
            .map_or_else(SharedString::default, |row| row.1.clone())
    });
    let linear = Scale::Linear {
        domain: Some(shape.bounds),
        reverse: false,
    };
    let categories = move || {
        if let Some(example) = shape.bar {
            Scale::Band(bar_band_options(
                example,
                band_step.map_or(0.0, |step| step.get()),
            ))
        } else if shape.continuous_x {
            Scale::Linear {
                domain: None,
                reverse: false,
            }
        } else {
            Scale::Point { reverse: false }
        }
    };
    let axis = if shape.horizontal {
        AxisPlacement::Left
    } else {
        AxisPlacement::Bottom
    };
    let data = move || {
        let rows = rows.get();
        Rows::from_columns(
            rows.len(),
            ["first", "second", "third"]
                .into_iter()
                .enumerate()
                .map(|(column, key)| (key.into(), rows.iter().map(|row| row.2[column]).collect())),
        )
    };
    let plot = plot()
        .w_full()
        .h_full()
        .data(data)
        .x_scale({
            let linear = linear.clone();
            move || {
                if shape.horizontal {
                    linear.clone()
                } else {
                    categories()
                }
            }
        })
        .y_scale(move || {
            if shape.horizontal {
                categories()
            } else {
                linear.clone()
            }
        })
        .accessibility_label(title)
        .accessibility_value(move || {
            let index = if let Some(selection) = shape.touch_selection.and_then(|touch| touch.get())
            {
                selection.index
            } else {
                if dismissed.get() {
                    return None;
                }
                hovered.get()? as usize
            };
            let rows = accessibility_rows.get();
            let row = rows.get(index)?;
            let values = row.2[..series_count]
                .iter()
                .enumerate()
                .map(|(index, value)| {
                    let value = format_value(*value);
                    match shape.series_labels.get(index) {
                        Some(label) => format!("{label} {value}"),
                        None => value,
                    }
                })
                .collect::<Vec<_>>()
                .join(", ");
            Some(PlotAccessibilityValue {
                text: Some(format!("{}, {values}", row.0).into()),
                ..Default::default()
            })
        })
        .on_hover_change(move |index: &Option<u32>| {
            if index.is_some()
                && let Some(touch) = shape.touch_selection
            {
                touch.set(None);
            }
            hovered.set(*index);
            dismissed.set(false);
        })
        .focus_visible(|style| style.ring(px(2.0)).ring_color(theme().ring))
        .tooltip_placement(TooltipPlacement::Pointer)
        .tooltip_offset(px(8.0))
        .tooltip_content(dynamic(move || {
            if dismissed.get()
                || shape
                    .touch_selection
                    .is_some_and(|touch| touch.get().is_some())
            {
                return None;
            }
            let rows = tooltip_rows.get();
            let row = rows.get(hovered.get()? as usize)?;
            if shape.icons {
                return Some(icon_tooltip(row.0.clone(), row.2));
            }
            let entries = series
                .iter()
                .enumerate()
                .map(|(index, series)| ChartTooltipRow::new(series.clone(), row.2[index]))
                .collect();
            Some(
                ChartTooltipContent::new(row.0.clone(), entries)
                    .indicator(shape.indicator)
                    .surface(),
            )
        }))
        .when(
            !interactive_range && (!shape.horizontal || shape.bar == Some(BarSpec::CustomLabel)),
            |plot| {
                let lines = grid()
                    .stroke_width(px(1.0))
                    .stroke_color(AdaptiveColor::new(rgb(0xf8f8f8), rgb(0x1d1d1d)));
                plot.child(if let Some(example) = shape.bar {
                    if example == BarSpec::CustomLabel {
                        lines.x(vec![0.0, 80.0, 160.0, 240.0, 320.0])
                    } else {
                        lines.y(move || bar_grid_ticks(example, window().width.0 >= 768.0))
                    }
                } else if let Some(ticks) = &shape.grid_ticks {
                    let ticks = ticks.clone();
                    lines.y(move || ticks.get())
                } else {
                    let max = shape.bounds[1];
                    lines.y(move || {
                        if window().width.0 >= 768.0 {
                            vec![0.0, max * 0.25, max * 0.5, max * 0.75, max]
                        } else {
                            vec![0.0, max * 0.25, max * 0.5, max]
                        }
                    })
                })
            },
        )
        .when(shape.row_labels, |plot| {
            plot.child(
                plot_axis()
                    .placement(axis)
                    .format(axis_labels)
                    .label_style(move || {
                        // Center short month names in the full category band,
                        // even when its midpoint falls on a half pixel.
                        if !shape.horizontal
                            && shape.bar != Some(BarSpec::Active)
                            && let Some(step) = band_step
                            && step.get() >= 32.0
                        {
                            return AxisLabelStyle::from(Style::from(
                                StyleRefinement::default().w(px(step.get())),
                            ));
                        }
                        AxisLabelStyle::default()
                    })
                    .label_class(move || {
                        // Recharts uses the same Cartesian tick fill in both themes.
                        let class = if shape.horizontal {
                            "pr-4 text-xs text-right text-[#666666]"
                        } else if shape.bar.is_some() {
                            "pt-[13px] text-xs text-center text-[#666666]"
                        } else if interactive_range {
                            "pt-[11px] text-xs text-center text-[#666666]"
                        } else {
                            "pt-2 text-xs text-center text-[#666666]"
                        };
                        Some(class.into())
                    }),
            )
        })
        .map(|plot| match shape.palette {
            Some(palette) => plot.color_scale(ColorScale::Ordinal(palette)),
            None => plot,
        });
    let plot = if let (Some(step), Some(example)) = (band_step, shape.bar) {
        // BandScale centers capped bands. Recharts leaves the unused
        // fraction after the bar. Keep the ticks and hit regions centered.
        let offset = move || px(bar_band_offset(example, step.get()));
        let layer = view()
            .absolute()
            .inset(px(0.0))
            .pointer_events(PointerEvents::None)
            .children(marks);
        plot.child(if shape.horizontal {
            layer.translate_y(offset)
        } else {
            layer.translate_x(offset)
        })
    } else {
        plot.children(marks)
    };
    if interactive_range {
        chart_tooltip_keys(view().size_full(), hovered, dismissed)
            .child(plot)
            .into_element()
    } else if let Some(step) = band_step {
        view()
            .size_full()
            .on_layout(move |bounds: &Bounds<Points>| {
                let extent = if shape.horizontal {
                    bounds.size.height
                } else {
                    bounds.size.width
                };
                step.set(extent.0 / row_count);
            })
            .child(plot)
            .into_element()
    } else {
        plot.into_element()
    }
}

pub(super) const BAR_BAND_PADDING: f32 = 0.2;
pub(super) const PAIRED_BAR_GAP: f32 = 4.0;

pub(super) fn paired_bar_width_for_band(available: f32) -> f32 {
    ((available - PAIRED_BAR_GAP) / 2.0).floor().max(0.0)
}

fn bar_band_offset(example: BarSpec, step: f32) -> f32 {
    let available = step * (1.0 - BAR_BAND_PADDING);
    bar_band_options(example, step)
        .max_band_width
        .map_or(0.0, |width| (width.0 - available) / 2.0)
}

fn bar_band_options(example: BarSpec, step: f32) -> BandScale {
    let mut bands = BandScale::default();
    bands.padding_inner = percentage(BAR_BAND_PADDING);
    bands.padding_outer = percentage(BAR_BAND_PADDING / 2.0);
    let available = step * (1.0 - BAR_BAND_PADDING);
    if example == BarSpec::Multiple {
        // The reference keeps a four-point gap and rounds each bar down to
        // whole points, leaving any remainder inside the category spacing.
        let gap = PAIRED_BAR_GAP;
        let bar_width = paired_bar_width_for_band(available);
        if bar_width > 0.0 {
            bands.max_band_width = Some(px(2.0 * bar_width + gap));
            bands.group_padding = percentage(gap / (bar_width + gap));
        } else {
            bands.group_padding = percentage(0.16);
        }
    } else if available >= 1.0 {
        bands.max_band_width = Some(px(available.floor()));
    }
    bands
}

fn chart_tooltip_keys(scope: View, hovered: Signal<Option<u32>>, dismissed: Signal<bool>) -> View {
    // After a touch selection, the player can consume Escape on press
    // without clearing the hovered point. The focused plot still sees
    // the release, which can clear the tooltip and its announced value.
    let escape = KeyCapture::keys(Keystroke::parse("escape", os()));
    scope
        .capture_keys(move || {
            if hovered.get().is_some() && !dismissed.get() {
                escape.clone()
            } else {
                KeyCapture::None
            }
        })
        .on_key_up(move |event: &KeyEvent| {
            if event.modifiers != Default::default() {
                return;
            }
            match event.key.as_ref() {
                "Escape" if hovered.get().is_some() => dismissed.set(true),
                "Home" | "End" | "ArrowLeft" | "ArrowRight" => dismissed.set(false),
                _ => {}
            }
        })
        .on_mouse_move(move |_: &MouseEvent| dismissed.set(false))
}

fn icon_tooltip(label: SharedString, values: [f64; 3]) -> View {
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
        .child(text(label).text_xs().font_weight(FontWeight::MEDIUM))
        .children(
            [(false, "Desktop"), (true, "Mobile")]
                .into_iter()
                .enumerate()
                .map(|(index, (rising, label))| {
                    view()
                        .style_with(|style| style.flex_row().items_center().gap(px(6.0)))
                        .child(trend_icon(rising, 16.0))
                        .child(text(label).text_xs())
                        .child(text(format_value(values[index])).text_xs().tabular_nums())
                }),
        )
}

fn trend_icon(rising: bool, size: f32) -> CanvasView {
    let path = if rising {
        "M16 7h6v6 M22 7l-8.5 8.5-5-5L2 17"
    } else {
        "M16 17h6v-6 M22 17l-8.5-8.5-5 5L2 7"
    };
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
    .flex_shrink_0()
    .accessibility_elements_hidden(true)
}

// Keep the label and icon in one line box. Centering two flex children
// separately rounds the width of the text before the browser places it.
fn centered_trend_caption() -> Text {
    // For this fixed Geist Medium run, NSH centers a 205.14px advance.
    // Blink paints 205.0625px. Restore the lost fraction of the left edge
    // after Blink quantizes the inline position to 1/64 CSS px.
    const WEB_CAPTION_OFFSET: f32 = 3.0 / 64.0;
    text(TREND_LABEL)
        .when(cfg!(target_arch = "wasm32"), |label| {
            label.translate_x(px(WEB_CAPTION_OFFSET))
        })
        .w_full()
        .text_center()
        .text_sm()
        .line_height(px(16.0))
        .text_color(CHART_INK)
        .font_weight(FontWeight::MEDIUM)
        .child(
            view()
                .align_middle()
                .w(px(24.0))
                .h(px(14.0))
                .items_end()
                .justify_center()
                // The inline middle anchor sits below the line-box center.
                .when(cfg!(target_arch = "wasm32"), |icon| {
                    icon.translate_y(px(-1.0))
                })
                .child(trend_icon(true, 16.0)),
        )
}

fn trend_caption() -> View {
    view()
        .flex_row()
        .items_center()
        .gap(px(6.0))
        .text_color(CHART_INK)
        .child(
            text(TREND_LABEL)
                .text_sm()
                .line_height(px(20.0))
                .font_weight(FontWeight::MEDIUM),
        )
        .child(trend_icon(true, 16.0))
}

fn centered_month_labels(rows: &[Values]) -> AnyElement {
    // The outer months stay centered on their ticks even when part of
    // the text extends past the plotted data. An even-width box lets the
    // text engine center the actual glyph run without rounding its width first.
    plot_label()
        .direction(LayoutDirection::Ltr)
        .texts(
            rows.iter()
                .enumerate()
                .map(|(index, (_, label, _))| {
                    PlotText::new(*label, index as f64, 0.0)
                        .align(PlotTextAlign::Center)
                        .class("w-8 pt-[10.5px] text-xs text-center text-[#666666]")
                })
                .collect::<Vec<_>>(),
        )
        .into_element()
}

fn area_example(title: &'static str, example: AreaSpec) -> View {
    let single = matches!(
        example,
        AreaSpec::Natural | AreaSpec::Linear | AreaSpec::Step
    );
    let expanded = example == AreaSpec::Expanded;
    let curve = match example {
        AreaSpec::Linear => None,
        AreaSpec::Step => Some(LineInterpolation::Step),
        _ => Some(LineInterpolation::Natural),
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
        .then(|| area_legend(example == AreaSpec::Icons));
    let colors = (0..count).rev();
    let mut marks = colors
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
                .curve(Curve::Linear)
                .y0(Some(AreaY0::from(RowAccessor::from_fn(move |row| {
                    edge(row, index + 1)
                }))))
                .y1(RowAccessor::from_fn(move |row| edge(row, index)))
                .stroke_color(move || series_color(index))
                .stroke_width(px(1.0))
                .when_some(
                    curve.and_then(|curve| {
                        curve.band_samples(
                            (0..rows.len()).map(|row| [edge(row, index + 1), edge(row, index)]),
                        )
                    }),
                    |mark, samples| {
                        mark.data(samples)
                            .x(RowAccessor::key("x"))
                            .y0(AreaY0::from(RowAccessor::key("lower")))
                            .y1(RowAccessor::key("upper"))
                            .hover_dot_class("hidden")
                    },
                );
            if example == AreaSpec::Gradient {
                let color = series_color(index);
                mark = mark.background_style(move |style| {
                    style
                        .bg_linear_to_b()
                        .gradient_from(color.opacity(0.32))
                        .gradient_from_position(percentage(0.05))
                        .gradient_to(color.opacity(0.04))
                        .gradient_to_position(percentage(0.95))
                });
            } else {
                let opacity = if expanded && index == 2 { 0.1 } else { 0.4 };
                mark = mark.fill_color(move || series_color(index).opacity(opacity));
            }
            mark.into_element()
        })
        .collect::<Vec<_>>();
    let bounds = if expanded {
        [0.0, 100.0]
    } else if single {
        [0.0, 320.0]
    } else {
        [0.0, 600.0]
    };
    let axes = example == AreaSpec::Axes;
    let grid_ticks = axes.then_some([0.0_f64, 300.0, 600.0]);
    let touch_selection = axes.then(|| signal(None));
    if !axes {
        marks.push(centered_month_labels(&rows));
    }
    let insets = [
        if axes { 40.0 } else { 12.0 },
        if expanded { 12.0 } else { 0.0 },
        12.0,
        if legend.is_some() { 58.0 } else { 30.0 },
    ];
    let plot = detailed_chart(
        title,
        rows.to_vec(),
        series,
        ChartShape {
            bar: None,
            continuous_x: true,
            horizontal: false,
            grid_ticks: grid_ticks.map(|ticks| Reactive::Static(ticks.to_vec())),
            touch_selection,
            row_labels: false,
            series_labels: &[],
            bounds,
            indicator: ChartIndicator::Line,
            icons: example == AreaSpec::Icons,
            palette: None,
        },
        marks,
    )
    .into_element();
    let plot = match (grid_ticks, touch_selection) {
        (Some(ticks), Some(touched)) => area_axes(plot, rows, ticks, touched).into_element(),
        _ => plot,
    };
    cartesian_card(
        title,
        if expanded {
            "Showing total visitors for the last 6months"
        } else {
            "Showing total visitors for the last 6 months"
        },
        "January - June 2024",
        1.0,
        insets,
        plot,
        legend,
    )
}

fn area_legend(icons: bool) -> View {
    view()
        .flex_row()
        .flex_wrap()
        .justify_center()
        .gap_4()
        .text_color(CHART_INK)
        .children(
            AREA_SERIES_LABELS
                .into_iter()
                .enumerate()
                .map(|(index, label)| {
                    let marker = if icons {
                        trend_icon(index == 1, 12.0)
                            .text_color(|| theme().muted_foreground)
                            .into_element()
                    } else {
                        view()
                            .size(px(8.0))
                            .flex_shrink_0()
                            .rounded(px(2.0))
                            .bg(series_color(index))
                            .into_element()
                    };
                    view()
                        .flex_row()
                        .items_center()
                        .gap(px(6.0))
                        .child(marker)
                        .child(text(label).text_xs().line_height(px(16.0)))
                }),
        )
}

#[derive(Clone, Copy, PartialEq)]
struct AreaTouchSelection {
    index: usize,
    x: f32,
    y: f32,
    width: f32,
    height: f32,
}

fn area_axes(
    plot: AnyElement,
    rows: [Values; 6],
    ticks: [f64; 3],
    touched: Signal<Option<AreaTouchSelection>>,
) -> View {
    // The chart keeps its full plot height and centers the outer month labels on their ticks.
    let last_month = (rows.len() - 1) as f32;
    let touch_rows = std::rc::Rc::new(
        rows.iter()
            .map(|(label, tick, values)| ((*label).into(), (*tick).into(), *values))
            .collect(),
    );
    view()
        .relative()
        .size_full()
        .child(area_touch_plot(
            plot,
            Reactive::Static(touch_rows),
            ticks[2],
            touched,
        ))
        .children(ticks.into_iter().rev().enumerate().map(|(index, tick)| {
            text(format_value(tick))
                .absolute()
                .right(percentage(1.0))
                .mr(px(8.0))
                .top(percentage(index as f32 / 2.0))
                .mt(px(if index == 0 { 1.0 } else { -8.0 }))
                .w(px(32.0))
                .text_right()
                .text_xs()
                .text_color(|| theme().muted_foreground)
        }))
        .children(rows.into_iter().enumerate().map(|(index, (_, label, _))| {
            text(label)
                .absolute()
                .left(percentage(index as f32 / last_month))
                .top(percentage(1.0))
                .mt(px(11.0))
                .ml(px(-16.0))
                .w(px(32.0))
                .text_center()
                .text_xs()
                .text_color(|| theme().muted_foreground)
        }))
}

fn area_touch_plot(
    plot: AnyElement,
    rows: Reactive<ChartRows>,
    max_value: f64,
    touched: Signal<Option<AreaTouchSelection>>,
) -> View {
    let selection_rows = rows.clone();
    let keyboard_rows = rows.clone();
    let area_rows = rows.clone();
    let area_edge = computed(move || {
        LineInterpolation::Natural.samples(area_rows.get().iter().map(|row| row.2[0] + row.2[1]))
    });
    let touch_keys = KeyCapture::keys(
        ["left", "right", "home", "end"]
            .into_iter()
            .filter_map(|key| Keystroke::parse(key, os()).ok()),
    );
    let anchor = element_ref();
    let measured = stored(None::<Measurement>);
    let tap_origin = stored(None::<Point<Points>>);
    let request_id = stored(0_u64);
    let outlined = signal(false);
    let tooltip_size = signal(size(px(0.0), px(0.0)));
    let dismiss = move || {
        request_id.replace(request_id.get().wrapping_add(1));
        measured.replace(None);
        tap_origin.replace(None);
        outlined.set(false);
        touched.set(None);
    };
    let select = move |measurement: Measurement, position: Point<Points>, completed_tap: bool| {
        let width = measurement.frame.size.width.0;
        let height = measurement.frame.size.height.0;
        if width <= 0.0 || height <= 0.0 {
            return;
        }
        let last_index = selection_rows.get().len().saturating_sub(1);
        let x = (position.x.0 - measurement.page.x.0).clamp(0.0, width);
        let y = (position.y.0 - measurement.page.y.0).clamp(0.0, height);
        let column = x / width * last_index as f32;
        if completed_tap {
            outlined.set(area_edge.get().is_some_and(|edge| {
                area_contains_touch(
                    &edge,
                    f64::from(column),
                    (1.0 - f64::from(y / height)) * max_value,
                )
            }));
        }
        let index = column.round() as usize;
        touched.set(Some(AreaTouchSelection {
            index,
            x: index as f32 / last_index.max(1) as f32 * width,
            y,
            width,
            height,
        }));
    };
    view()
        .relative()
        .size_full()
        .element_ref(&anchor)
        .capture_keys(move || {
            if touched.get().is_some() {
                touch_keys.clone()
            } else {
                KeyCapture::None
            }
        })
        .on_key_down(move |event: &KeyEvent| {
            if event.modifiers != Default::default() {
                return;
            }
            let Some(mut selection) = touched.get_untracked() else {
                return;
            };
            let last_index = keyboard_rows.get().len().saturating_sub(1);
            selection.index = match event.key.as_ref() {
                "Home" => 0,
                "End" => last_index,
                "ArrowLeft" => selection.index.saturating_sub(1).min(last_index),
                "ArrowRight" => (selection.index + 1).min(last_index),
                _ => return,
            };
            selection.x = selection.index as f32 / last_index.max(1) as f32 * selection.width;
            touched.set(Some(selection));
        })
        .on_touch(move |event: &TouchEvent| {
            let [finger] = event.points.as_slice() else {
                dismiss();
                return;
            };
            if finger.pointer_type != PointerType::Touch || !finger.changed {
                return;
            }
            let position = finger.page;
            match event.phase {
                TouchPhase::Cancel => return dismiss(),
                TouchPhase::Start => {
                    measured.replace(None);
                    tap_origin.replace(Some(position));
                }
                TouchPhase::Move => {
                    if tap_origin.get().is_some_and(|origin| {
                        (position.x.0 - origin.x.0).hypot(position.y.0 - origin.y.0) > 8.0
                    }) {
                        tap_origin.replace(None);
                    }
                }
                TouchPhase::End => {
                    if tap_origin.replace(None).is_none() {
                        return;
                    }
                }
            }
            let completed_tap = event.phase == TouchPhase::End;
            if let Some(measurement) = measured.get() {
                select(measurement, position, completed_tap);
                return;
            }
            let id = request_id.get().wrapping_add(1);
            request_id.replace(id);
            let measurement = anchor.measure();
            let select = select.clone();
            spawn(async move {
                if let Some(measurement) = measurement.await
                    && request_id.get() == id
                {
                    measured.replace(Some(measurement));
                    select(measurement, position, completed_tap);
                }
            });
        })
        .child(plot)
        .child(when(
            move || touched.get().is_some(),
            move || {
                overlay()
                    .anchor(&anchor)
                    .size(px(0.0))
                    .pointer_events(PointerEvents::None)
                    .accessibility_elements_hidden(true)
                    .on_press_outside(move |_: &Point<Points>| dismiss())
                    .on_cancel(dismiss)
            },
        ))
        .child(dynamic(move || {
            let selection = touched.get()?;
            let rows = rows.get();
            let row = rows.get(selection.index)?;
            let y = move |value| selection.height * (1.0 - (value / max_value) as f32);
            let horizontal_offset = move || {
                chart_touch_tooltip_offset(selection.x, tooltip_size.get().width.0, selection.width)
            };
            let labels = ["Desktop", "Mobile"];
            let entries = (0..2)
                .rev()
                .map(|index| {
                    let series =
                        ChartSeries::new(labels[index], labels[index], move || series_color(index));
                    ChartTooltipRow::new(series, row.2[index])
                })
                .collect();
            Some(
                view()
                    .absolute()
                    .inset(px(0.0))
                    .pointer_events(PointerEvents::None)
                    .accessibility_elements_hidden(true)
                    .child(when(
                        move || outlined.get(),
                        move || {
                            let peak = area_edge
                                .get()
                                .and_then(|edge| {
                                    edge.column("value")?.iter().copied().reduce(f64::max)
                                })
                                .unwrap_or_default();
                            view()
                                .test_id("chart-touch-focus-outline")
                                .absolute()
                                .left(px(-3.0))
                                .right(px(-3.0))
                                .top(px(y(peak) - 3.0))
                                .bottom(px(-1.0))
                                .rounded(px(3.0))
                                .border(px(2.0))
                                .border_color(AdaptiveColor::new(rgb(0xd0d0d0), rgb(0x424242)))
                        },
                    ))
                    .children([row.2[0] + row.2[1], row.2[1]].into_iter().enumerate().map(
                        |(index, value)| {
                            view()
                                .absolute()
                                .left(px(selection.x - 4.0))
                                .top(px(y(value) - 4.0))
                                .size(px(8.0))
                                .rounded_full()
                                .bg(move || series_color(index))
                        },
                    ))
                    .child(
                        view()
                            .absolute()
                            .left(horizontal_offset)
                            .translate_x(move || {
                                let offset = horizontal_offset().0;
                                px(offset - offset.round())
                            })
                            .top(move || {
                                chart_touch_tooltip_offset(
                                    selection.y,
                                    tooltip_size.get().height.0,
                                    selection.height,
                                )
                            })
                            .on_layout(move |bounds: &Bounds<Points>| tooltip_size.set(bounds.size))
                            .child(ChartTooltipContent::new(row.0.clone(), entries)),
                    ),
            )
        }))
}

fn area_contains_touch(samples: &Rows, column: f64, value: f64) -> bool {
    let (Some(xs), Some(ys)) = (samples.column("x"), samples.column("value")) else {
        return false;
    };
    let right = xs.partition_point(|&x| x < column);
    let upper = if right == 0 || right == xs.len() {
        ys[right.min(xs.len() - 1)]
    } else {
        let left = right - 1;
        let fraction = (column - xs[left]) / (xs[right] - xs[left]);
        ys[left] + (ys[right] - ys[left]) * fraction
    };
    value <= upper
}

fn chart_touch_tooltip_offset(point: f32, tooltip: f32, available: f32) -> Points {
    let offset = 10.0;
    let after = point + offset;
    px(if after + tooltip <= available {
        after
    } else {
        (point - offset - tooltip).max(0.0)
    })
}

const ACTIVE_BAR_INDEX: usize = 2;
const ACTIVE_BAR_RADIUS: f32 = 8.0;

fn active_bar_outline(count: usize, fraction: f32) -> CanvasView {
    let plot_size = signal(Size::new(px(0.0), px(0.0)));
    canvas(move || {
        let size = plot_size.get();
        let step = size.width.0 / count as f32;
        let width = (step * (1.0 - BAR_BAND_PADDING)).floor();
        let height = size.height.0 * fraction;
        if width <= 0.0 || height <= 0.0 {
            return Painter::new();
        }
        // The outline shares the translated layer with the mark.
        let left = (ACTIVE_BAR_INDEX as f32 + 0.5) * step - width / 2.0;
        Painter::new()
            .stroke_style(resolved_series_color(ACTIVE_BAR_INDEX))
            .line_width(2.0)
            .line_dash(&[px(4.0), px(4.0)])
            .begin_path()
            .round_rect(
                Bounds::new(
                    Point::new(px(left), px(size.height.0 - height)),
                    Size::new(px(width), px(height)),
                ),
                px(ACTIVE_BAR_RADIUS),
            )
            .stroke()
    })
    .test_id("chart-active-bar-outline")
    .absolute()
    .inset(px(0.0))
    .on_layout(move |bounds: &Bounds<Points>| plot_size.set(bounds.size))
    .pointer_events(PointerEvents::None)
    .accessibility_elements_hidden(true)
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
        rows[ACTIVE_BAR_INDEX].2[0] = 275.0;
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
    let corners = match example {
        BarSpec::Stacked => {
            let mut radii = BarCornerRadii::default();
            radii.bottom_left = px(4.0);
            radii.bottom_right = px(4.0);
            radii
        }
        BarSpec::Negative => BarCornerRadii::default(),
        _ => BarCornerRadii::all(px(match example {
            BarSpec::Active => ACTIVE_BAR_RADIUS,
            BarSpec::Horizontal | BarSpec::Mixed => 5.0,
            BarSpec::Default | BarSpec::Label => 8.0,
            _ => 4.0,
        })),
    };
    let mut primary = bar().value(RowAccessor::key("first")).corner_radii(corners);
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
        if negative {
            Some(OrdinalScale::new(
                ["positive", "negative"],
                [resolved_series_color(0), resolved_series_color(1)],
            ))
        } else {
            Some(OrdinalScale::new(
                rows.iter().map(|row| row.0),
                (0..rows.len()).map(|index| {
                    if example == BarSpec::Active && index == ACTIVE_BAR_INDEX {
                        resolved_series_color(index).opacity(0.8)
                    } else {
                        resolved_series_color(index)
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
            .label_class(if example == BarSpec::CustomLabel {
                "pl-2 text-xs text-foreground"
            } else {
                "pb-2 text-xs text-foreground"
            }),
        BarSpec::Active => primary.inactive_opacity(Some(percentage(0.45))),
        BarSpec::Stacked => primary.stack("visitors"),
        _ => primary,
    };
    let mut marks = vec![primary.into_element()];
    if paired {
        let corners = if example == BarSpec::Stacked {
            let mut radii = BarCornerRadii::default();
            radii.top_left = px(4.0);
            radii.top_right = px(4.0);
            radii
        } else {
            BarCornerRadii::all(px(4.0))
        };
        let secondary = bar()
            .value(RowAccessor::key("second"))
            .corner_radii(corners)
            .fill_color(|| series_color(1))
            .when(example == BarSpec::Stacked, |bar| bar.stack("visitors"));
        marks.push(secondary.into_element());
    }
    if example == BarSpec::CustomLabel {
        let months = rows
            .iter()
            .enumerate()
            .map(|(index, row)| {
                PlotText::new(row.0, 0.0, index as f64)
                    .class("pl-2 -translate-y-1/2 text-xs text-background")
            })
            .collect::<Vec<_>>();
        // The x scale starts at the physical left edge even in RTL.
        marks.push(
            plot_label()
                .direction(LayoutDirection::Ltr)
                .texts(months)
                .into_element(),
        );
    }
    if negative {
        let labels = rows
            .iter()
            .enumerate()
            .map(|(index, row)| {
                let value = row.2[0];
                let below = value < 0.0;
                PlotText::new(row.0, index as f64, value)
                    .align(PlotTextAlign::Center)
                    .class(if below {
                        "pt-0.5 text-xs"
                    } else {
                        "pb-0.5 -translate-y-full text-xs"
                    })
                    .style(StyleRefinement::default().text_color(series_color(usize::from(below))))
            })
            .collect::<Vec<_>>();
        marks.push(plot_label().texts(labels).into_element());
    }
    let bounds = match example {
        BarSpec::Negative => [-300.0, 300.0],
        BarSpec::Stacked => [0.0, 600.0],
        BarSpec::Active => [0.0, 280.0],
        BarSpec::Mixed => [0.0, 280.0],
        _ => [0.0, 320.0],
    };
    if example == BarSpec::Active {
        let fraction = (rows[ACTIVE_BAR_INDEX].2[0] / bounds[1]) as f32;
        marks.push(active_bar_outline(rows.len(), fraction).into_element());
    }
    let chart = detailed_chart(
        title,
        rows,
        series,
        ChartShape {
            bar: Some(example),
            continuous_x: false,
            horizontal,
            grid_ticks: None,
            touch_selection: None,
            row_labels: !negative && example != BarSpec::CustomLabel,
            series_labels: &[],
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
    );
    bar_card(title, example, chart)
}

fn bar_grid_ticks(example: BarSpec, desktop: bool) -> Vec<f64> {
    let ticks: &[f64] = match (example, desktop) {
        (BarSpec::Stacked, true) => &[0.0, 150.0, 300.0, 600.0],
        (BarSpec::Stacked, false) => &[0.0, 300.0, 600.0],
        (BarSpec::Negative, _) => &[-300.0, -150.0, 0.0, 150.0, 300.0],
        (BarSpec::Active, true) => &[0.0, 70.0, 140.0, 210.0, 280.0],
        (BarSpec::Active, false) => &[0.0, 70.0, 140.0, 280.0],
        (BarSpec::Label, false) => &[0.0, 160.0, 320.0],
        (BarSpec::Multiple, false) => &[0.0, 80.0, 160.0, 320.0],
        _ => &[0.0, 80.0, 160.0, 240.0, 320.0],
    };
    ticks.to_vec()
}

fn bar_card(title: &'static str, example: BarSpec, plot: impl IntoElement) -> View {
    // The chart's outer frame is 16:9. Its axes, value labels, and legend
    // reserve different insets inside that frame.
    let [left, top, right, bottom] = match example {
        BarSpec::Horizontal => [40.0, 0.0, 0.0, 0.0],
        BarSpec::Mixed => [60.0, 0.0, 0.0, 0.0],
        BarSpec::CustomLabel => [0.0, 0.0, 16.0, 0.0],
        BarSpec::Label => [0.0, 20.0, 0.0, 30.0],
        BarSpec::Negative => [5.0, 5.0, 5.0, 5.0],
        BarSpec::Stacked => [5.0, 5.0, 5.0, 63.0],
        _ => [5.0, 5.0, 5.0, 35.0],
    };
    cartesian_card(
        title,
        "January - June 2024",
        "Showing total visitors for the last 6 months",
        0.0,
        [left, top, right, bottom],
        plot,
        (example == BarSpec::Stacked).then(|| {
            view()
                .flex_row()
                .justify_center()
                .gap_4()
                .translate_y(px(-5.0))
                .children(
                    ["Desktop", "Mobile"]
                        .into_iter()
                        .enumerate()
                        .map(|(index, label)| {
                            view()
                                .flex_row()
                                .items_center()
                                .gap(px(6.0))
                                .child(
                                    view()
                                        .size(px(8.0))
                                        .flex_shrink_0()
                                        .rounded(px(2.0))
                                        .bg(move || series_color(index)),
                                )
                                .child(text(label).text_xs())
                        }),
                )
        }),
    )
}

fn cartesian_card(
    title: &'static str,
    description: &'static str,
    period: &'static str,
    trend_offset: f32,
    [left, top, right, bottom]: [f32; 4],
    plot: impl IntoElement,
    legend: Option<View>,
) -> View {
    Card::new()
        .spacing(0.0)
        .content(CardContent::new(
            view()
                .p(px(25.0))
                .gap(px(24.0))
                .font_family("Foundation Preview 11")
                .child(
                    view()
                        .gap_2()
                        .child(
                            text(title)
                                .role(AccessibilityRole::Header)
                                .text_base()
                                .line_height(px(16.0))
                                .text_color(CHART_INK)
                                .font_weight(FontWeight::SEMIBOLD)
                                .translate_y(px(-1.0)),
                        )
                        .child(
                            text(description)
                                .text_sm()
                                .line_height(px(20.0))
                                .text_color(|| theme().muted_foreground),
                        ),
                )
                .child(
                    view()
                        .relative()
                        .w_full()
                        .aspect_ratio(16.0 / 9.0)
                        .child(
                            view()
                                .size_full()
                                .pl(px(left))
                                .pt(px(top))
                                .pr(px(right))
                                .pb(px(bottom))
                                .child(plot),
                        )
                        .child(legend.map(|content| {
                            view().absolute().w_full().bottom(px(0.0)).child(content)
                        })),
                )
                .child(
                    view()
                        .gap_2()
                        .child(trend_caption().h(px(14.0)).translate_y(px(trend_offset)))
                        .child(
                            text(period)
                                .text_sm()
                                .line_height(px(16.0))
                                .translate_y(px(1.0))
                                .text_color(|| theme().muted_foreground),
                        ),
                ),
        ))
        .surface()
        .style_with(chart_card_style)
}

// The reference includes both the start day and June 30.
const AREA_RANGES: [(&str, &str, usize); 3] = [
    ("90d", "Last 3 months", 91),
    ("30d", "Last 30 days", 31),
    ("7d", "Last 7 days", 8),
];
const AREA_SERIES_LABELS: [&str; 2] = ["Desktop", "Mobile"];
const AREA_RANGE_INSET: f32 = 5.0;

fn selected_area_range(value: Option<&str>) -> (&'static str, &'static str, usize) {
    AREA_RANGES
        .into_iter()
        .find(|(key, _, _)| value == Some(*key))
        .unwrap_or(AREA_RANGES[0])
}

fn area_range_select(range: Signal<Option<SharedString>>) -> impl IntoElement {
    let trigger = view()
        .w_full()
        .h(px(36.0))
        .px(px(12.0))
        .flex_row()
        .items_center()
        .justify_between()
        .gap_2()
        .rounded(px(8.0))
        .border(px(1.0))
        .border_color(AdaptiveColor::new(rgb(0xe5e5e5), rgb(0x383838)))
        .bg(AdaptiveColor::new(rgb(0xffffff), rgb(0x1f1f1f)))
        .focus_visible(|style| style.ring(px(2.0)).ring_color(theme().ring))
        .child(
            text(move || selected_area_range(range.get().as_deref()).1)
                .text_sm()
                .whitespace_nowrap()
                .accessibility_elements_hidden(true),
        )
        .child(
            canvas(
                Painter::new()
                    .stroke_style_from_view(SvgPaint::CurrentColor)
                    .line_width(1.5)
                    .line_cap(LineCap::Round)
                    .line_join(LineJoin::Round)
                    .stroke_svg("M4 6l4 4 4-4"),
            )
            .size(px(16.0))
            .flex_shrink_0()
            .text_color(|| theme().muted_foreground)
            .accessibility_elements_hidden(true),
        );
    let choices = AREA_RANGES.iter().fold(
        SelectContent::new().align_item_with_trigger(false),
        |content, &(key, label, _)| content.item(SelectItem::new(key, label)),
    );
    Select::new(
        "Date range",
        SelectTrigger::new(SelectValue::new(AREA_RANGES[0].1)).surface(trigger),
        choices,
    )
    .value(range)
}

fn area_range_legend(foreground: AdaptiveColor) -> View {
    let available = signal(0.0_f32);
    let widths = AREA_SERIES_LABELS.map(|_| signal(0.0_f32));
    let marker_size = 8.0;
    let marker_gap = 6.0;
    let item_gap = 16.0;
    view()
        .flex_row()
        .flex_wrap()
        .justify_center()
        .gap(px(item_gap))
        .on_layout(move |bounds: &Bounds<Points>| available.set(bounds.size.width.0))
        .text_color(foreground)
        .children(
            AREA_SERIES_LABELS
                .into_iter()
                .enumerate()
                .map(|(index, label)| {
                    let left = signal(0.0_f32);
                    view()
                        .flex_row()
                        .items_center()
                        .gap(px(marker_gap))
                        .on_layout(move |bounds: &Bounds<Points>| left.set(bounds.origin.x.0))
                        .translate_x(move || {
                            let [desktop, mobile] = widths.map(|width| width.get());
                            let available = available.get();
                            let markers = 2.0 * (marker_size + marker_gap);
                            if desktop == 0.0
                                || mobile == 0.0
                                || desktop.ceil() + mobile.ceil() + markers + item_gap > available
                            {
                                return px(0.0);
                            }
                            // The text's painted width can be narrower than its rounded
                            // layout box. Center the legend using the painted widths.
                            let start = (available - desktop - mobile - markers - item_gap) / 2.0;
                            let offset = if index == 0 {
                                0.0
                            } else {
                                desktop + marker_size + marker_gap + item_gap
                            };
                            px(start + offset - left.get())
                        })
                        .child(
                            view()
                                .size(px(marker_size))
                                .flex_shrink_0()
                                .rounded(px(2.0))
                                .bg(move || series_color(index)),
                        )
                        .child(text(label).text_xs().whitespace_nowrap().on_text_layout(
                            move |geometry| {
                                if let Some(line) = geometry.lines().first() {
                                    widths[index].set(line.width.0);
                                }
                            },
                        ))
                }),
        )
}

fn interactive_area() -> View {
    let range = signal(Some(SharedString::from(AREA_RANGES[0].0)));
    let series = [
        ChartSeries::new("desktop", AREA_SERIES_LABELS[0], || series_color(0)),
        ChartSeries::new("mobile", AREA_SERIES_LABELS[1], || series_color(1)),
    ];
    let desktop = || window().width.0 >= 640.0;
    let foreground = CHART_INK;
    Card::new()
        .spacing(0.0)
        .content(CardContent::new(
            view()
                .p(px(1.0))
                .font_family(CHART_FONT)
                .child(
                    view()
                        .h(px(85.0))
                        .px(px(24.0))
                        .pt(px(22.0))
                        .flex_row()
                        .items_start()
                        .justify_between()
                        .border_b(px(1.0))
                        .border_color(|| theme().border)
                        .child(
                            view()
                                .gap_1()
                                .translate_y(px(-2.0))
                                .child(
                                    text("Area Chart - Interactive")
                                        .role(AccessibilityRole::Header)
                                        .text_base()
                                        .line_height(px(16.0))
                                        .font_weight(FontWeight::SEMIBOLD)
                                        .text_color(foreground)
                                        .translate_y(px(-1.0)),
                                )
                                .child(
                                    text("Showing total visitors for the last 3 months")
                                        .text_sm()
                                        .line_height(px(20.0))
                                        .text_color(|| theme().muted_foreground),
                                ),
                        )
                        .child(when(desktop, move || {
                            view()
                                .w(px(160.0))
                                .flex_shrink_0()
                                .child(area_range_select(range))
                        })),
                )
                .child(
                    view()
                        .px(px(8.0))
                        .pt(px(40.0))
                        .pb(px(24.0))
                        .style_when(desktop, |style| style.px(px(24.0)).pt(px(48.0)))
                        .child(
                            view()
                                .h(px(250.0))
                                .relative()
                                .child(
                                    view()
                                        .size_full()
                                        .px(px(AREA_RANGE_INSET))
                                        .pt(px(5.0))
                                        .pb(px(63.0))
                                        .child(date_range_chart(range, series)),
                                )
                                .child(
                                    view()
                                        .absolute()
                                        .w_full()
                                        .bottom(px(5.0))
                                        .child(area_range_legend(foreground)),
                                ),
                        ),
                ),
        ))
        .surface()
        .style_with(chart_card_style)
}

fn date_range_chart(
    range: Signal<Option<SharedString>>,
    series: [ChartSeries; 2],
) -> impl IntoElement {
    let count = computed(move || selected_area_range(range.get().as_deref()).2);
    let rows = computed(move || {
        let start = DAILY_VISITORS.len() - count.get();
        std::rc::Rc::new(
            DAILY_VISITORS
                .iter()
                .copied()
                .enumerate()
                .skip(start)
                .map(|(index, [desktop, mobile])| {
                    let label = SharedString::from(chart_date(index));
                    (
                        label.clone(),
                        label,
                        [
                            f64::from(desktop),
                            f64::from(mobile),
                            f64::from(desktop + mobile),
                        ],
                    )
                })
                .collect::<Vec<_>>(),
        )
    });
    let plot_size = signal(size(px(0.0), px(0.0)));
    let date_widths = signal(Vec::new());
    let touched = signal(None);
    let max_value = 1200.0;
    let marks = [1, 0].into_iter().flat_map(|index| {
        let samples = computed(move || {
            LineInterpolation::Natural.band_samples(rows.get().iter().map(|row| {
                let values = row.2;
                if index == 0 {
                    [values[1], values[2]]
                } else {
                    [0.0, values[1]]
                }
            }))
        });
        let fill = area()
            .curve(Curve::Linear)
            .data(move || samples.get())
            .x(RowAccessor::key("x"))
            .y0(AreaY0::from(RowAccessor::key("lower")))
            .y1(RowAccessor::key("upper"))
            .hover_dot_class("hidden")
            .background_style(move |style| {
                let color = series_color(index);
                style
                    .bg_linear_to_b()
                    .gradient_from(color.opacity(0.48))
                    .gradient_from_position(percentage(0.05))
                    .gradient_to(color.opacity(0.06))
                    .gradient_to_position(percentage(0.95))
            })
            .into_element();
        [
            fill,
            area_range_stroke(rows.into_reactive(), plot_size, max_value, index).into_element(),
        ]
    });
    view()
        .relative()
        .size_full()
        .on_layout(move |bounds: &Bounds<Points>| plot_size.set(bounds.size))
        .child(area_range_grid(plot_size))
        .child(area_touch_plot(
            detailed_chart_rows(
                "Area Chart - Interactive",
                rows.into_reactive(),
                series.to_vec(),
                ChartShape {
                    bar: None,
                    continuous_x: true,
                    horizontal: false,
                    grid_ticks: None,
                    touch_selection: Some(touched),
                    row_labels: false,
                    series_labels: &AREA_SERIES_LABELS,
                    bounds: [0.0, max_value],
                    indicator: ChartIndicator::Dot,
                    icons: false,
                    palette: None,
                },
                marks.collect(),
            )
            .into_element(),
            rows.into_reactive(),
            max_value,
            touched,
        ))
        .child(chart_date_measurement(date_widths))
        .child(dynamic(move || {
            view()
                .absolute()
                .inset(px(0.0))
                .pointer_events(PointerEvents::None)
                .children(date_labels(
                    rows.get().len(),
                    plot_size.get().width.0,
                    &date_widths.get(),
                    AREA_RANGE_INSET,
                    false,
                ))
        }))
}

fn area_range_stroke(
    rows: Reactive<ChartRows>,
    plot_size: Signal<Size<Points>>,
    max_value: f64,
    index: usize,
) -> CanvasView {
    let coordinates = computed(move || {
        let key = if index == 0 { 2 } else { 1 };
        let values: Vec<_> = rows.get().iter().map(|row| row.2[key]).collect();
        let controls = natural_control_points(&values);
        (values, controls)
    });
    canvas(move || {
        // Keep the stroke's cubic segments. The filled Area mark uses sampled
        // rows, whose short line joins change the stroke's antialiasing.
        let size = plot_size.get();
        let (values, controls) = coordinates.get();
        let step = size.width.0 / controls.len() as f32;
        let y = |value| 1.0 + size.height.0 * (1.0 - (value / max_value) as f32);
        let at = |column: f32, value| point(px(1.0 + column * step), px(y(value)));
        let mut painter = Painter::new()
            .stroke_style(resolved_series_color(index))
            .line_width(1.0)
            .begin_path()
            .move_to(1.0, y(values[0]));
        for ((segment, &(first, second)), &end) in controls.iter().enumerate().zip(&values[1..]) {
            let start = segment as f32;
            painter = painter.bezier_curve_to(
                at(start + 1.0 / 3.0, first),
                at(start + 2.0 / 3.0, second),
                at(start + 1.0, end),
            );
        }
        painter.stroke()
    })
    .absolute()
    .inset(px(-1.0))
    .pointer_events(PointerEvents::None)
    .accessibility_elements_hidden(true)
}

fn area_range_grid(plot_size: Signal<Size<Points>>) -> CanvasView {
    // Use the exact scale positions, including half-pixel rows. Leave a
    // pixel around the plot so the stroke can straddle its top and bottom.
    canvas(move || {
        let size = plot_size.get();
        let mut painter = Painter::new()
            .stroke_style_from_view(SvgPaint::CurrentColor)
            .line_width(1.0)
            .begin_path();
        for index in 0..=4 {
            let y = 1.0 + size.height.0 * index as f32 / 4.0;
            painter = painter.move_to(1.0, y).line_to(size.width.0 + 1.0, y);
        }
        painter.stroke()
    })
    .absolute()
    .inset(px(-1.0))
    .text_color(AdaptiveColor::new(rgb(0xf2f2f2), rgb(0x232323)))
    .pointer_events(PointerEvents::None)
    .accessibility_elements_hidden(true)
}

fn chart_date(index: usize) -> String {
    let (month, day) = daily_month_day(index);
    format!("{month} {day}")
}

fn chart_date_measurement(widths: Signal<Vec<f32>>) -> View {
    let dates = (0..DAILY_VISITORS.len())
        .map(chart_date)
        .collect::<Vec<_>>()
        .join("\n");
    // The web text engine rounds measured box widths up. Use the actual line
    // advances so labels near the minimum tick gap are included consistently.
    view()
        .absolute()
        .w_full()
        .h(px(0.0))
        .overflow_hidden()
        .invisible()
        .child(
            text(dates)
                .flex_shrink_0()
                .text_xs()
                .whitespace_nowrap()
                .on_text_layout(move |geometry| {
                    let measured: Vec<_> =
                        geometry.lines().iter().map(|line| line.width.0).collect();
                    if measured.len() == DAILY_VISITORS.len() && widths.get_untracked() != measured
                    {
                        widths.set(measured);
                    }
                }),
        )
}

fn date_labels(count: usize, width: f32, date_widths: &[f32], inset: f32, band: bool) -> Vec<Text> {
    if width <= 0.0 || count == 0 || count > DAILY_VISITORS.len() {
        return Vec::new();
    }
    // The selected range always ends on the last day. Preserve its label
    // and fill from right to left with a 32px minimum gap between dates.
    let step = width / if band { count } else { (count - 1).max(1) } as f32;
    let right = width + inset;
    let mut end = right;
    let mut ticks = Vec::new();
    for index in (0..count).rev() {
        // Some native text engines do not report multi-line advances.
        // Reserve four ems for the longest short date until measured.
        let day = DAILY_VISITORS.len() - count + index;
        let date_width = date_widths.get(day).copied().unwrap_or(48.0);
        let half = date_width / 2.0;
        let point = index as f32 + if band { 0.5 } else { 0.0 };
        let center = (step * point).min(right - half);
        if center - half >= -inset && center + half <= end {
            let label = chart_date(day);
            let left = center - half;
            ticks.push(
                text(label)
                    .absolute()
                    .left(px(left.round()))
                    .top(percentage(1.0))
                    .mt(px(11.0))
                    .w(px(2.0 * half + 1.0))
                    .translate_x(px(left - left.round()))
                    .translate_y(px(-0.5))
                    .whitespace_nowrap()
                    .text_xs()
                    .text_color(rgb(0x666666)),
            );
            end = center - half - 32.0;
        }
    }
    ticks.reverse();
    ticks
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
enum LineSpec {
    Natural,
    Linear,
    Step,
    Multiple,
    Dots,
    CustomDots,
    ColorDots,
    Label,
    CustomLabel,
}

fn line_example(title: &'static str, example: LineSpec) -> View {
    let browser_data = matches!(example, LineSpec::ColorDots | LineSpec::CustomLabel);
    let rows = if browser_data {
        BROWSERS.to_vec()
    } else {
        monthly_values().to_vec()
    };
    let curve = match example {
        LineSpec::Linear => None,
        LineSpec::Step => Some(LineInterpolation::Step),
        LineSpec::Multiple => Some(LineInterpolation::Monotone),
        _ => Some(LineInterpolation::Natural),
    };
    let mut series = vec![ChartSeries::new(
        "first",
        if browser_data { "Visitors" } else { "Desktop" },
        move || series_color(usize::from(browser_data)),
    )];
    let mut marks = vec![line_example_mark(
        "first",
        usize::from(browser_data),
        curve,
        rows.iter().map(|row| row.2[0]),
    )];
    if matches!(
        example,
        LineSpec::Dots | LineSpec::Label | LineSpec::CustomLabel
    ) {
        marks.push(
            dot()
                .value(RowAccessor::key("first"))
                .r(DotRadius::from(px(4.0)))
                .fill_color(move || series_color(usize::from(browser_data)))
                .into_element(),
        );
    }
    let palette = match example {
        LineSpec::Multiple => {
            series.push(ChartSeries::new("second", "Mobile", || series_color(1)));
            marks.push(line_example_mark(
                "second",
                1,
                curve,
                rows.iter().map(|row| row.2[1]),
            ));
            None
        }
        LineSpec::CustomDots => {
            marks.push(
                dot()
                    .value(RowAccessor::key("first"))
                    .r(DotRadius::from(px(6.0)))
                    .fill_color(|| series_color(1))
                    .stroke_color(|| theme().background)
                    .stroke_width(px(2.0))
                    .into_element(),
            );
            None
        }
        LineSpec::ColorDots => {
            marks.push(
                dot()
                    .value(RowAccessor::key("first"))
                    .r(DotRadius::from(px(6.0)))
                    .color(RowText::from_fn(|index| BROWSERS[index].0.into()))
                    .stroke_color(|| theme().background)
                    .stroke_width(px(2.0))
                    .into_element(),
            );
            Some(OrdinalScale::new(
                BROWSERS.map(|row| row.0),
                (0..BROWSERS.len()).map(resolved_series_color),
            ))
        }
        LineSpec::Label | LineSpec::CustomLabel => {
            let labels = rows
                .iter()
                .enumerate()
                .map(|(index, row)| {
                    let text = if example == LineSpec::Label {
                        format_value(row.2[0])
                    } else {
                        row.0.to_owned()
                    };
                    PlotText::new(text, index as f64, row.2[0])
                        .align(PlotTextAlign::Center)
                        .class("-mt-2 -translate-y-full text-xs text-foreground")
                })
                .collect::<Vec<_>>();
            marks.push(plot_label().texts(labels).into_element());
            None
        }
        _ => None,
    };
    let insets = match example {
        LineSpec::ColorDots | LineSpec::CustomLabel => [24.0, 24.0, 24.0, 0.0],
        LineSpec::Label => [12.0, 20.0, 12.0, 30.0],
        _ => [12.0, 0.0, 12.0, 30.0],
    };
    if !browser_data {
        marks.push(centered_month_labels(&rows));
    }
    let grid_ticks = match example {
        LineSpec::Label => Some(
            (|| {
                if window().width.0 >= 768.0 {
                    vec![0.0_f64, 80.0, 160.0, 240.0, 320.0]
                } else {
                    vec![0.0_f64, 160.0, 320.0]
                }
            })
            .into_reactive(),
        ),
        LineSpec::CustomLabel => Some(Reactive::Static(vec![0.0, 70.0, 140.0, 210.0, 280.0])),
        _ => None,
    };
    cartesian_card(
        title,
        "January - June 2024",
        "Showing total visitors for the last 6 months",
        if example == LineSpec::Multiple {
            1.0
        } else {
            0.0
        },
        insets,
        detailed_chart(
            title,
            rows,
            series,
            ChartShape {
                bar: None,
                continuous_x: true,
                horizontal: false,
                grid_ticks,
                touch_selection: None,
                row_labels: false,
                series_labels: &[],
                bounds: [0.0, if browser_data { 280.0 } else { 320.0 }],
                indicator: ChartIndicator::Dot,
                icons: false,
                palette,
            },
            marks,
        ),
        None,
    )
}

fn line_example_mark(
    key: &'static str,
    color_index: usize,
    interpolation: Option<LineInterpolation>,
    values: impl IntoIterator<Item = f64>,
) -> AnyElement {
    line()
        .y(RowAccessor::key(key))
        .curve(Curve::Linear)
        .stroke_width(px(2.0))
        .stroke_color(move || series_color(color_index))
        .when_some(
            interpolation.and_then(|curve| curve.samples(values)),
            |line, samples| {
                line.data(samples)
                    .x(RowAccessor::key("x"))
                    .y(RowAccessor::key("value"))
                    .hover_dot_class("hidden")
            },
        )
        .into_element()
}

fn daily_interactive(title: &'static str, plot_name: &'static str, kind: ChartKind) -> View {
    let selected = signal(0usize);
    let totals = std::array::from_fn::<_, 2, _>(|series| {
        DAILY_VISITORS
            .iter()
            .map(|row| u32::from(row[series]))
            .sum::<u32>()
    });
    let bar_chart = kind == ChartKind::Bar;
    let series = ChartConfig::new([
        ChartSeries::new("desktop", "Desktop", move || {
            series_color(usize::from(bar_chart))
        }),
        ChartSeries::new("mobile", "Mobile", move || {
            series_color(usize::from(!bar_chart))
        }),
    ]);
    let desktop = || window().width.0 >= 640.0;
    let foreground = CHART_INK;
    let controls = view().style_with(|style| style.flex_row()).children(
        ["Desktop", "Mobile"]
            .into_iter()
            .enumerate()
            .map(|(index, label)| {
                view()
                    .role(AccessibilityRole::Button)
                    .label(label)
                    .focusable(true)
                    .style_with(|style| {
                        style
                            .min_w(px(0.0))
                            .justify_center()
                            .gap(px(4.0))
                            .px(px(24.0))
                            .py(px(16.0))
                            .border_t(px(1.0))
                            .border_color(theme().border)
                    })
                    .style_when(move || !desktop(), |style| style.flex_1())
                    .style_when(desktop, |style| {
                        style
                            .flex_none()
                            .border_t(px(0.0))
                            .border_l(px(1.0))
                            .px(px(32.0))
                            .py(px(24.0))
                    })
                    .style_when(
                        move || index == 1 && !desktop(),
                        |style| style.border_l(px(1.0)),
                    )
                    .style_when(
                        move || selected.get() == index,
                        |style| style.bg(theme().muted.opacity(0.5)),
                    )
                    .focus_visible(|style| style.ring(px(2.0)).ring_color(theme().ring))
                    .accessibility_state(move || AccessibilityState {
                        pressed: Some(if selected.get() == index {
                            Checked::True
                        } else {
                            Checked::False
                        }),
                        ..Default::default()
                    })
                    .on_press(move || selected.set(index))
                    .child(
                        text(label)
                            .text_xs()
                            .text_color(|| theme().muted_foreground),
                    )
                    .child(
                        text(format_value(f64::from(totals[index])))
                            .text_lg()
                            .font_weight(FontWeight::BOLD)
                            .text_color(foreground)
                            .whitespace_nowrap()
                            .line_height(px(18.0))
                            .translate_y(px(-1.0))
                            .style_when(desktop, |style| {
                                style.text_size(px(30.0)).line_height(px(30.0))
                            }),
                    )
            }),
    );
    let header = view()
        .style_with(|style| style.border_b(px(1.0)).border_color(theme().border))
        .style_when(desktop, |style| style.flex_row())
        .style_when(move || !desktop(), |style| style.gap(px(8.0)))
        .child(
            view()
                .style_with(|style| {
                    style
                        .flex_1()
                        .justify_center()
                        .px(px(24.0))
                        .pt(px(16.0))
                        .pb(px(12.0))
                        .gap(px(4.0))
                })
                .style_when(desktop, |style| style.py(px(0.0)))
                .child(
                    text(title)
                        .text_base()
                        .font_weight(FontWeight::SEMIBOLD)
                        .line_height(px(16.0))
                        .text_color(foreground)
                        .translate_y(px(-1.0)),
                )
                .child(
                    text("Showing total visitors for the last 3 months")
                        .text_sm()
                        .text_color(|| theme().muted_foreground),
                ),
        )
        .child(controls);
    Card::new()
        .spacing(0.0)
        .content(CardContent::new(
            view()
                .font_family("Foundation Preview 11")
                .style_when(desktop, |style| style.p(px(1.0)))
                .style_when(
                    move || !desktop(),
                    move |style| {
                        style
                            .px(px(1.0))
                            .pt(px(1.0))
                            .pb(px(if bar_chart { 1.0 } else { 17.0 }))
                    },
                )
                .child(header)
                .child(
                    view()
                        .style_with(|style| style.px(px(20.0)).pt(px(24.0)).pb(px(4.0)))
                        .style_when(desktop, |style| {
                            style.px(px(36.0)).pt(px(48.0)).pb(px(28.0))
                        })
                        .child({
                            let rows = DAILY_VISITORS
                                .iter()
                                .enumerate()
                                .map(|(index, points)| {
                                    let (month, day) = daily_month_day(index);
                                    ChartRow::new(
                                        format!("{month} {day}, 2024"),
                                        points.map(f64::from),
                                    )
                                })
                                .collect();
                            // The reference chart reserves 30 of its 250px for the axis.
                            let plot = ChartContainer::new(plot_name, series, rows)
                                .kind(kind)
                                .active_series(move || Some(selected.get()))
                                .height(220.0)
                                .grid()
                                .plot_options(daily_plot_options(bar_chart))
                                .plot_marks(move || {
                                    (bar_chart && !desktop() && os() == Os::Web)
                                        .then(|| daily_bar_marks(selected).into_element())
                                })
                                .tooltip(ChartIndicator::Dot);
                            let plot = if kind == ChartKind::Line {
                                plot.monotone_line()
                            } else {
                                plot
                            };
                            let width = signal(0.0);
                            let advances = signal(Vec::new());
                            view()
                                .pb(px(26.0))
                                .style_when(
                                    move || bar_chart && !desktop() && os() != Os::Web,
                                    |style| style.translate_x(px(-1.0 / 3.0)),
                                )
                                .child(
                                    view()
                                        .relative()
                                        .on_layout(move |bounds: &Bounds<Points>| {
                                            width.set(bounds.size.width.0)
                                        })
                                        .child(plot.surface())
                                        .child(chart_date_measurement(advances))
                                        .child(dynamic(move || {
                                            view()
                                                .absolute()
                                                .inset(px(0.0))
                                                .pointer_events(PointerEvents::None)
                                                .children(date_labels(
                                                    DAILY_VISITORS.len(),
                                                    width.get(),
                                                    &advances.get(),
                                                    12.0,
                                                    bar_chart,
                                                ))
                                        })),
                                )
                        }),
                ),
        ))
        .surface()
        .style_with(chart_card_style)
}

fn daily_bar_marks(selected: Signal<usize>) -> CanvasView {
    let size = signal(Size::<Points>::default());
    canvas(move || {
        let size = size.get();
        let step = size.width.0 / DAILY_VISITORS.len() as f32;
        let bar_width = 0.8 * step;
        // The reference floors the width after reserving 10% of each category
        // at the start, so rounding does not shift the date ticks.
        let width = if bar_width > 1.0 {
            bar_width.floor()
        } else {
            bar_width
        };
        let series = selected.get();
        let mut painter = Painter::new().fill_style(resolved_series_color(1 - series));
        for (index, values) in DAILY_VISITORS.iter().enumerate() {
            let height = size.height.0 * f32::from(values[series]) / 600.0;
            painter = painter.fill_rect(
                (index as f32 + 0.1) * step,
                size.height.0 - height,
                width,
                height,
            );
        }
        painter
    })
    .absolute()
    .inset(px(0.0))
    .on_layout(move |bounds: &Bounds<Points>| {
        if size.get_untracked() != bounds.size {
            size.set(bounds.size);
        }
    })
    .pointer_events(PointerEvents::None)
    .accessibility_elements_hidden(true)
}

fn daily_month_day(index: usize) -> (&'static str, usize) {
    match index {
        0..30 => ("Apr", index + 1),
        30..61 => ("May", index - 29),
        _ => ("Jun", index - 60),
    }
}

fn daily_plot_options(bar_chart: bool) -> ChartPlotOptions {
    let band = move || {
        let mut band = BandScale::default();
        let padding = if bar_chart && window().width.0 < 640.0 {
            0.39
        } else {
            0.2
        };
        band.padding_inner = percentage(padding);
        band.padding_outer = percentage(padding / 2.0);
        band
    };
    ChartPlotOptions {
        band: Some(band.into_reactive()),
        value_domain: Some([0.0, 600.0]),
        axis_values: None,
        grid_values: Some(vec![0.0, 150.0, 300.0, 450.0, 600.0]),
        grid_color: Some(AdaptiveColor::new(rgb(0xf8f8f8), rgb(0x1d1d1d))),
        bar_radius: Some(px(0.0)),
    }
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
enum PieSpec {
    Simple,
    NoSeparator,
    Label,
    CustomLabel,
    LabelList,
    Legend,
    Donut,
    Active,
    CenterText,
    Stacked,
    Interactive,
}

fn pie_angle(values: [f64; 5], index: usize) -> Radians {
    let fraction = values[..index].iter().sum::<f64>() / values.iter().sum::<f64>();
    Radians(std::f32::consts::FRAC_PI_2 - std::f32::consts::TAU * fraction as f32)
}

fn interactive_pie_size() -> Points {
    px((chart_column_width().0 - 50.0).clamp(0.0, 300.0))
}

fn interactive_pie_radius() -> Points {
    px((interactive_pie_size().0 - 10.0).max(0.0) * 0.4)
}

fn pie_plot_size() -> Points {
    px(interactive_pie_size().0.min(250.0))
}

fn pie_plot_radius() -> Points {
    px((pie_plot_size().0 - 10.0).max(0.0) * 0.4)
}

fn pie_legend_plot_height() -> Points {
    px((interactive_pie_size().0 - 52.0).max(0.0))
}

fn pie_legend() -> View {
    view()
        .w(|| px((interactive_pie_size().0 - 10.0).max(0.0)))
        .self_center()
        .mt(px(-1.0))
        .flex_row()
        .flex_wrap()
        .justify_center()
        .gap_2()
        .children(BROWSERS.into_iter().enumerate().map(|(index, row)| {
            view()
                .w(|| px((interactive_pie_size().0 - 10.0).max(0.0) / 4.0))
                .flex_shrink_0()
                .flex_row()
                .items_center()
                .justify_center()
                .gap(px(6.0))
                .child(
                    view()
                        .size(px(8.0))
                        .rounded(px(2.0))
                        .bg(series_color(index)),
                )
                .child(text(row.0).text_xs().line_height(px(16.0)))
        }))
}

fn pie_labels(example: PieSpec, names: [&'static str; 5], values: [f64; 5]) -> CanvasView {
    let inside = example == PieSpec::LabelList;
    canvas(move || {
        let center = pie_plot_size().0 / 2.0;
        let radius = pie_plot_radius().0;
        let label_radius = if inside { radius / 2.0 } else { radius + 20.0 };
        let painter = Painter::new()
            .font("12px \"Foundation Preview 11\"")
            .fill_style_from_view(SvgPaint::CurrentColor)
            .text_baseline(if inside {
                CanvasTextBaseline::Middle
            } else {
                CanvasTextBaseline::Alphabetic
            });
        (0..values.len()).fold(painter, |painter, index| {
            let angle = (pie_angle(values, index).0 + pie_angle(values, index + 1).0) / 2.0;
            let (x, y) = angle.sin_cos();
            let label_x = center + label_radius * x;
            let label_y = center - label_radius * y + if inside { 1.0 } else { 0.0 };
            let painter = if example == PieSpec::Label {
                painter
                    .stroke_color(resolved_series_color(index))
                    .line_width(1.0)
                    .begin_path()
                    .move_to(center + radius * x, center - radius * y)
                    .line_to(label_x, label_y)
                    .stroke()
            } else {
                painter
            };
            let align = if inside {
                CanvasTextAlign::Center
            } else if x < 0.0 {
                CanvasTextAlign::Right
            } else {
                CanvasTextAlign::Left
            };
            let label = if inside {
                names[index].to_owned()
            } else {
                format_value(values[index])
            };
            painter
                .text_align(align)
                .fill_text(&label, label_x, label_y)
        })
    })
    .absolute()
    .size(pie_plot_size)
    .z_index(1)
    .text_color(move || {
        if inside {
            theme().background
        } else {
            theme().foreground
        }
    })
    .pointer_events(PointerEvents::None)
    .accessibility_elements_hidden(true)
}

fn interactive_pie_card(
    title: &'static str,
    months: [&'static str; 5],
    selected: Signal<Option<SharedString>>,
    month_index: impl Fn() -> usize + Copy + 'static,
    values: [f64; 5],
    chart: View,
) -> View {
    let trigger = view()
        .w_full()
        .h(px(36.0))
        .px(px(10.0))
        .flex_row()
        .items_center()
        .gap_2()
        .rounded(px(8.0))
        .border(px(1.0))
        .border_color(AdaptiveColor::new(rgb(0xe5e5e5), rgb(0x383838)))
        .bg(AdaptiveColor::new(rgb(0xffffff), rgb(0x1f1f1f)))
        .focus_visible(|style| style.ring(px(2.0)).ring_color(theme().ring))
        .child(
            view()
                .size(px(12.0))
                .rounded(px(2.0))
                .bg(move || series_color(month_index()))
                .accessibility_elements_hidden(true),
        )
        .child(
            text(move || months[month_index()])
                .flex_1()
                .text_xs()
                .accessibility_elements_hidden(true),
        )
        .child(
            canvas(
                Painter::new()
                    .stroke_style_from_view(SvgPaint::CurrentColor)
                    .line_width(1.5)
                    .line_cap(LineCap::Round)
                    .line_join(LineJoin::Round)
                    .stroke_svg("M4 6l4 4 4-4"),
            )
            .size(px(16.0))
            .text_color(|| theme().muted_foreground)
            .accessibility_elements_hidden(true),
        );
    let options = months.into_iter().fold(
        SelectContent::new()
            .align(nsh_core::overlay::Align::End)
            .align_item_with_trigger(false),
        |menu, month| menu.item(SelectItem::new(month, month)),
    );
    Card::new()
        .spacing(0.0)
        .content(CardContent::new(
            view()
                .p(px(1.0))
                .font_family(CHART_FONT)
                .child(
                    view()
                        .pt(px(23.0))
                        .px(px(24.0))
                        .child(chart_card_heading(title).gap(px(5.0)))
                        .child(
                            view().mt(px(8.0)).w(px(130.0)).self_end().child(
                                Select::new(
                                    "Select month",
                                    SelectTrigger::new(SelectValue::new("January"))
                                        .surface(trigger),
                                    options,
                                )
                                .value(selected),
                            ),
                        ),
                )
                .child(chart.mt(px(24.0)).child(chart_center_label(
                    move || format_value(values[month_index()]),
                    30.0,
                    7.0,
                ))),
        ))
        .surface()
        .style_with(chart_card_style)
        .min_h(|| px(interactive_pie_size().0 + 158.0))
}

fn pie_example(title: &'static str, example: PieSpec) -> View {
    let months = ["January", "February", "March", "April", "May"];
    let show_months = matches!(example, PieSpec::Interactive | PieSpec::Stacked);
    let selected = signal(Some(SharedString::from(months[0])));
    let month_index = move || {
        selected
            .get()
            .and_then(|value| months.iter().position(|month| *month == value.as_ref()))
            .unwrap_or(0)
    };
    let names = if show_months {
        months
    } else {
        BROWSERS.map(|row| row.0)
    };
    let values = if show_months {
        [186.0, 305.0, 237.0, 173.0, 209.0]
    } else if example == PieSpec::CenterText {
        [275.0, 200.0, 287.0, 173.0, 190.0]
    } else {
        BROWSERS.map(|row| row.2[0])
    };
    let total = values.iter().sum::<f64>();
    let hole = if matches!(
        example,
        PieSpec::Donut | PieSpec::Active | PieSpec::CenterText | PieSpec::Interactive
    ) {
        60.0
    } else {
        0.0
    };
    let colors = OrdinalScale::new(names, (0..names.len()).map(resolved_series_color));
    let category = || RowText::from_fn(move |index| names[index].into());
    let hovered = signal(None::<u32>);
    let dismissed = signal(false);
    let chart = plot()
        .w(pie_plot_size)
        .h(pie_plot_size)
        .when(example == PieSpec::Legend, |plot| {
            plot.w(interactive_pie_size).h(pie_legend_plot_height)
        })
        .when(example == PieSpec::Interactive, |plot| {
            plot.w(interactive_pie_size).h(interactive_pie_size)
        })
        .data(Rows::from_columns(
            values.len(),
            [
                ("visitors".into(), values.to_vec()),
                ("mobile".into(), vec![80.0, 200.0, 120.0, 190.0, 130.0]),
            ],
        ))
        .color_scale(ColorScale::Ordinal(colors))
        .x_scale(Scale::Linear {
            domain: Some([0.0, 100.0]),
            reverse: false,
        })
        .y_scale(Scale::Linear {
            domain: Some([0.0, 100.0]),
            reverse: false,
        })
        .accessibility_label(title)
        .accessibility_value(move || {
            if dismissed.get() {
                return None;
            }
            let index = hovered.get()? as usize;
            Some(PlotAccessibilityValue {
                text: Some(
                    format!("{}, {} visitors", names[index], format_value(values[index])).into(),
                ),
                ..Default::default()
            })
        })
        .on_hover_change(move |index: &Option<u32>| {
            hovered.set(*index);
            dismissed.set(false);
        })
        .focus_visible(|style| style.ring(px(2.0)).ring_color(theme().ring))
        .tooltip_placement(TooltipPlacement::Pointer)
        .tooltip_offset(px(8.0))
        .tooltip_content(dynamic(move || {
            if dismissed.get() {
                return None;
            }
            let index = hovered.get()? as usize;
            let entries = if example == PieSpec::Stacked {
                vec![
                    ChartTooltipRow::new(
                        ChartSeries::new("desktop", "Desktop", move || series_color(index)),
                        values[index],
                    ),
                    ChartTooltipRow::new(
                        ChartSeries::new("mobile", "Mobile", move || series_color(index)),
                        [80.0, 200.0, 120.0, 190.0, 130.0][index],
                    ),
                ]
            } else {
                vec![ChartTooltipRow::new(
                    ChartSeries::new(
                        "visitors",
                        if example == PieSpec::Interactive {
                            "Desktop"
                        } else {
                            "Visitors"
                        },
                        move || series_color(index),
                    ),
                    values[index],
                )]
            };
            let content = ChartTooltipContent::new(names[index], entries);
            Some(if example == PieSpec::Interactive {
                content.hide_label().surface()
            } else {
                content.surface()
            })
        }))
        .child(
            pie()
                .value(RowAccessor::key("visitors"))
                .color(category())
                .start_angle(deg(90.0))
                .end_angle(deg(-270.0))
                .inner_radius(px(hole))
                .outer_radius(pie_plot_radius)
                .when(example == PieSpec::Stacked, |pie| {
                    pie.outer_radius(px(60.0))
                })
                .when(example == PieSpec::Legend, |pie| {
                    pie.outer_radius(|| px((pie_legend_plot_height().0 - 10.0).max(0.0) * 0.4))
                })
                .when(example == PieSpec::Interactive, |pie| {
                    pie.outer_radius(interactive_pie_radius)
                }),
        )
        .when(example == PieSpec::Stacked, |chart| {
            chart.child(
                pie()
                    .value(RowAccessor::key("mobile"))
                    .color(category())
                    .start_angle(deg(90.0))
                    .end_angle(deg(-270.0))
                    .inner_radius(px(70.0))
                    .outer_radius(px(90.0)),
            )
        })
        .when(example == PieSpec::Active, |chart| {
            chart.child(
                arc()
                    .start_angle(pie_angle(values, 0))
                    .end_angle(pie_angle(values, 1))
                    .inner_radius(px(hole))
                    .outer_radius(|| px(pie_plot_radius().0 + 10.0))
                    .fill_color(|| series_color(0))
                    .style_with(|style| style.z_index(1)),
            )
        })
        .when(example == PieSpec::Interactive, |chart| {
            let sector = || {
                arc()
                    .start_angle(move || pie_angle(values, month_index()))
                    .end_angle(move || pie_angle(values, month_index() + 1))
                    .fill_color(move || series_color(month_index()))
                    .style_with(|style| style.z_index(1))
            };
            chart
                .child(
                    sector()
                        .inner_radius(px(hole))
                        .outer_radius(|| px(interactive_pie_radius().0 + 10.0)),
                )
                .child(
                    sector()
                        .inner_radius(|| px(interactive_pie_radius().0 + 12.0))
                        .outer_radius(|| px(interactive_pie_radius().0 + 25.0)),
                )
        });

    let chart = chart_tooltip_keys(
        view().relative().items_center().justify_center(),
        hovered,
        dismissed,
    )
    .child(chart);
    if example == PieSpec::Interactive {
        return interactive_pie_card(title, months, selected, month_index, values, chart);
    }
    Card::new()
        .spacing(0.0)
        .content(CardContent::new(
            view()
                .p(px(1.0))
                .font_family(CHART_FONT)
                .child(
                    view()
                        .px(px(24.0))
                        .pt(px(23.0))
                        .child(chart_card_heading(title).gap(px(9.0))),
                )
                .child(
                    chart
                        .mt(px(24.0))
                        .when(
                            matches!(
                                example,
                                PieSpec::Label | PieSpec::CustomLabel | PieSpec::LabelList
                            ),
                            |chart| chart.child(pie_labels(example, names, values)),
                        )
                        .when(example == PieSpec::CenterText, |chart| {
                            chart.child(
                                chart_center_label(move || format_value(total), 30.0, 6.0)
                                    .gap(px(2.0)),
                            )
                        }),
                )
                .child(if example == PieSpec::Legend {
                    pie_legend()
                } else {
                    chart_trend_footer()
                }),
        ))
        .surface()
        .style_with(chart_card_style)
        .min_h(move || {
            if example == PieSpec::Legend {
                px(interactive_pie_size().0 + 118.0)
            } else {
                px(pie_plot_size().0 + 180.0)
            }
        })
}

fn chart_trend_footer() -> View {
    view()
        .mt(px(24.0))
        .gap_2()
        .items_center()
        .child(centered_trend_caption())
        .child(
            text("Showing total visitors for the last 6 months")
                .w_full()
                .text_center()
                .text_sm()
                .line_height(px(14.0))
                .text_color(|| theme().muted_foreground),
        )
}

fn chart_card_heading(title: &'static str) -> View {
    view()
        .gap_1()
        .child(
            text(title)
                .role(AccessibilityRole::Header)
                .text_base()
                .line_height(px(16.0))
                .font_weight(FontWeight::SEMIBOLD),
        )
        .child(
            text("January - June 2024")
                .text_sm()
                .line_height(px(20.0))
                .text_color(|| theme().muted_foreground),
        )
}

fn chart_center_label(value: impl Fn() -> String + 'static, size: f32, offset: f32) -> View {
    view()
        .absolute()
        .items_center()
        .translate_y(px(offset))
        .pointer_events(PointerEvents::None)
        .child(
            text(move || SharedString::from(value()))
                .text_size(px(size))
                .line_height(px(size + 2.0))
                .font_weight(FontWeight::BOLD),
        )
        .child(
            text("Visitors")
                .text_xs()
                .line_height(px(16.0))
                .text_color(|| theme().muted_foreground),
        )
}

const DAILY_VISITORS: [[u16; 2]; 91] = [
    [222, 150],
    [97, 180],
    [167, 120],
    [242, 260],
    [373, 290],
    [301, 340],
    [245, 180],
    [409, 320],
    [59, 110],
    [261, 190],
    [327, 350],
    [292, 210],
    [342, 380],
    [137, 220],
    [120, 170],
    [138, 190],
    [446, 360],
    [364, 410],
    [243, 180],
    [89, 150],
    [137, 200],
    [224, 170],
    [138, 230],
    [387, 290],
    [215, 250],
    [75, 130],
    [383, 420],
    [122, 180],
    [315, 240],
    [454, 380],
    [165, 220],
    [293, 310],
    [247, 190],
    [385, 420],
    [481, 390],
    [498, 520],
    [388, 300],
    [149, 210],
    [227, 180],
    [293, 330],
    [335, 270],
    [197, 240],
    [197, 160],
    [448, 490],
    [473, 380],
    [338, 400],
    [499, 420],
    [315, 350],
    [235, 180],
    [177, 230],
    [82, 140],
    [81, 120],
    [252, 290],
    [294, 220],
    [201, 250],
    [213, 170],
    [420, 460],
    [233, 190],
    [78, 130],
    [340, 280],
    [178, 230],
    [178, 200],
    [470, 410],
    [103, 160],
    [439, 380],
    [88, 140],
    [294, 250],
    [323, 370],
    [385, 320],
    [438, 480],
    [155, 200],
    [92, 150],
    [492, 420],
    [81, 130],
    [426, 380],
    [307, 350],
    [371, 310],
    [475, 520],
    [107, 170],
    [341, 290],
    [408, 450],
    [169, 210],
    [317, 270],
    [480, 530],
    [132, 180],
    [141, 190],
    [434, 380],
    [448, 490],
    [149, 200],
    [103, 160],
    [446, 400],
];

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
enum RadialSpec {
    Simple,
    Label,
    Grid,
    Text,
    Shape,
    Stacked,
}

fn radial_labels() -> CanvasView {
    const FONT: &str = r#"11px "Foundation Preview 11""#;
    let mut labels = Painter::new()
        .font(FONT)
        .fill_style_from_view(SvgPaint::CurrentColor)
        .text_align(CanvasTextAlign::Center)
        .text_baseline(CanvasTextBaseline::Middle);
    for (index, row) in BROWSERS.iter().enumerate() {
        let radius = 37.6 + index as f32 * 16.0;
        let mut advance = 0.0;
        // The reference starts each label five degrees along its ring.
        for (start, glyph) in row.0.char_indices() {
            let end = start + glyph.len_utf8();
            let next = measure_text(FONT, &row.0[..end]).0;
            let angle = deg(85.0).0 - (advance + next) / (2.0 * radius);
            labels = labels
                .save()
                .translate(125.0 + radius * angle.cos(), 125.0 + radius * angle.sin())
                .rotate(angle - std::f32::consts::FRAC_PI_2)
                .fill_text(&row.0[start..end], 0.0, 0.0)
                .restore();
            advance = next;
        }
    }
    canvas(labels)
        .absolute()
        .size(px(250.0))
        .z_index(2)
        .text_color(rgb(0xffffff))
        .mix_blend_mode(BlendMode::Luminosity)
        .pointer_events(PointerEvents::None)
        .accessibility_elements_hidden(true)
}

fn radial_example(title: &'static str, example: RadialSpec) -> View {
    const STACKED_MOBILE_VISITORS: u16 = 570;
    const STACKED_DESKTOP_VISITORS: u16 = 1260;
    const VISITOR_DOMAIN: u16 = 275;
    const GRID_VISITOR_STEP: u16 = 20;
    const GRID_SPOKES: u16 = VISITOR_DOMAIN / GRID_VISITOR_STEP + 1;

    let center_value = match example {
        RadialSpec::Text => Some(200),
        RadialSpec::Shape => Some(1260),
        RadialSpec::Stacked => Some(STACKED_MOBILE_VISITORS + STACKED_DESKTOP_VISITORS),
        _ => None,
    };
    let track_color = || AdaptiveColor::new(rgb(0xf5f5f5), rgb(0x262626));
    let marks: Vec<AnyElement> = if center_value.is_some() {
        let (radius_in, radius_out, sweep, corner) = match example {
            RadialSpec::Text => (81.0, 89.0, 250.0, 4.0),
            RadialSpec::Shape => (68.0, 92.0, 100.0, 0.0),
            _ => (83.0, 107.0, 180.0, 5.0),
        };
        let add_value = |from: f32, to: f32, color: usize| {
            arc()
                .start_angle(deg(90.0 - from))
                .end_angle(deg(90.0 - to))
                .inner_radius(px(radius_in))
                .outer_radius(px(radius_out))
                .corner_radius(px(corner))
                .fill_color(move || series_color(color))
                .style_with(|style| style.z_index(1))
                .into_element()
        };
        if example == RadialSpec::Stacked {
            // The shadcn fixture scales the first sector against the largest series value.
            let split =
                sweep * f32::from(STACKED_MOBILE_VISITORS) / f32::from(STACKED_DESKTOP_VISITORS);
            vec![add_value(0.0, split, 1), add_value(split, sweep, 0)]
        } else {
            let (track_in, track_out) = if example == RadialSpec::Text {
                (80.0, 90.0)
            } else {
                (74.0, 86.0)
            };
            let track = arc()
                .outer_radius(px(track_out))
                .fill_color(track_color)
                .into_element();
            let center = arc()
                .outer_radius(px(track_in))
                .fill_color(|| theme().background)
                .into_element();
            vec![track, center, add_value(0.0, sweep, 1)]
        }
    } else {
        let label = example == RadialSpec::Label;
        let has_grid = example == RadialSpec::Grid;
        let mut marks = Vec::new();
        if has_grid {
            marks.push(
                radial_grid()
                    .circular(true)
                    .outer_radius(px(100.0))
                    .rings(vec![37.0, 51.0, 65.0, 79.0, 93.0])
                    .stroke_color(|| theme().border)
                    .stroke_width(px(1.0))
                    .into_element(),
            );
            // Each spoke represents a 20-visitor tick on the angular scale.
            marks.push(
                radial_grid()
                    .spokes(true)
                    .start_angle(deg(90.0))
                    .end_angle(deg(90.0
                        - 360.0 * f32::from((GRID_SPOKES - 1) * GRID_VISITOR_STEP)
                            / f32::from(VISITOR_DOMAIN)))
                    .inner_radius(px(30.0))
                    .outer_radius(px(100.0))
                    .stroke_color(|| theme().border)
                    .stroke_width(px(1.0))
                    .into_element(),
            );
        }
        for (index, row) in BROWSERS.into_iter().enumerate() {
            let (first_radius, step, thickness) = if has_grid {
                (31.4, 14.0, 11.0)
            } else {
                (31.6, 16.0, 12.0)
            };
            let radius = first_radius + index as f32 * step;
            if !has_grid {
                marks.push(
                    arc()
                        .inner_radius(px(radius))
                        .outer_radius(px(radius + thickness))
                        .fill_color(track_color)
                        .into_element(),
                );
            }
            let angle = if label { 180.0 } else { 90.0 };
            let sweep = (row.2[0] as f32 / f32::from(VISITOR_DOMAIN)
                * if label { 470.0 } else { 360.0 })
            .min(360.0);
            marks.push(
                arc()
                    .start_angle(deg(angle))
                    .end_angle(deg(angle - sweep))
                    .inner_radius(px(radius))
                    .outer_radius(px(radius + thickness))
                    .fill_color(move || series_color(index))
                    .style_with(|style| style.z_index(1))
                    .into_element(),
            );
        }
        marks
    };
    let accessible_label = if let Some(value) = center_value {
        format!("{title}, {} visitors", format_value(f64::from(value)))
    } else {
        let values = BROWSERS.map(|row| format!("{} {}", row.0, format_value(row.2[0])));
        format!("{title}, visitors: {}", values.join(", "))
    };
    let chart = plot()
        .w_full()
        .max_w(px(250.0))
        .h(px(250.0))
        .accessibility_label(accessible_label)
        .interactive(false)
        .when(example == RadialSpec::Grid, |chart| {
            chart.data(Rows::from_columns(usize::from(GRID_SPOKES), []))
        })
        .x_scale(Scale::Linear {
            domain: Some([0.0, 100.0]),
            reverse: false,
        })
        .y_scale(Scale::Linear {
            domain: Some([0.0, 100.0]),
            reverse: false,
        })
        .children(marks);
    Card::new()
        .spacing(0.0)
        .content(CardContent::new(
            view()
                .p(px(1.0))
                .font_family(CHART_FONT)
                .child(
                    view()
                        .px(px(24.0))
                        .pt(px(23.0))
                        .child(chart_card_heading(title).gap(px(9.0))),
                )
                .child(
                    view()
                        .mt(px(24.0))
                        .relative()
                        .items_center()
                        .justify_center()
                        .child(chart)
                        .when(example == RadialSpec::Label, |view| {
                            view.child(radial_labels())
                        })
                        .child(center_value.map(|value| {
                            let stacked = example == RadialSpec::Stacked;
                            chart_center_label(
                                move || format_value(f64::from(value)),
                                if stacked { 24.0 } else { 36.0 },
                                if stacked { -15.0 } else { 5.0 },
                            )
                            .gap(px(if stacked { 4.0 } else { 0.0 }))
                            .z_index(2)
                        })),
                )
                .child(chart_trend_footer()),
        ))
        .surface()
        .style_with(chart_card_style)
        .min_h(px(430.0))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn rounded_bar_bands_preserve_the_leading_gap() {
        for (example, step, expected) in [
            (BarSpec::Default, 359.0 / 6.0, 47.0),
            (BarSpec::Horizontal, 164.0 / 6.0, 21.0),
            (BarSpec::Active, 282.0 / 5.0, 45.0),
            (BarSpec::Multiple, 359.0 / 6.0, 46.0),
        ] {
            let width = bar_band_options(example, step).max_band_width.unwrap().0;
            assert_eq!(width, expected);
            let left = (step - width) / 2.0 + bar_band_offset(example, step);
            assert!((left - step * BAR_BAND_PADDING / 2.0).abs() < 0.001);
            assert_eq!(bar_band_offset(example, 0.0), 0.0);
        }
    }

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
