use components::{
    button::{Button, ButtonSize, ButtonVariant, button},
    chart::ChartKind,
    dialog::{Dialog, DialogContent, DialogHeader, DialogTitle, DialogTrigger},
};
use nsh_base::theme;
use nsh_core::{
    SvgPaint,
    canvas::{LineCap, LineJoin},
    element::{ClipboardWrite, set_clipboard},
    prelude::*,
};

use crate::examples::toggle_examples::icon;

use super::{CHART_FONT, Category, daily_interactive};

macro_rules! renderer {
    ($render:ident) => {
        include_str!(concat!(env!("OUT_DIR"), "/", stringify!($render), ".rs"))
    };
}

macro_rules! variant_example {
    ($render:ident, $title:ident, $kind:ident, $variant:ident) => {{
        let call = format!(
            "{}({:?}, {}::{:?})",
            stringify!($render),
            $title,
            stringify!($kind),
            $variant,
        );
        GalleryExample::new(
            $title,
            gallery::renderer!($render),
            call,
            $render($title, $variant),
        )
    }};
}

pub(super) use {renderer, variant_example};

pub(super) struct GalleryExample {
    title: &'static str,
    source: SharedString,
    chart: View,
}

impl GalleryExample {
    pub(super) fn new(
        title: &'static str,
        renderer: &'static str,
        call: String,
        chart: View,
    ) -> Self {
        Self {
            title,
            source: format!(
                "// Gallery source excerpt\nfn example() -> View {{\n    {call}\n}}\n\n{renderer}"
            )
            .into(),
            chart,
        }
    }

    pub(super) fn surface(self, category: Category) -> View {
        let Self {
            title,
            source,
            chart,
        } = self;
        let dialog = Dialog::new(signal(false));
        let (label, glyph) = category_icon(category);
        view()
            .gap(px(10.0))
            .test_id("chart-gallery-example")
            .child(
                view()
                    .h(px(24.0))
                    .pl(px(16.0))
                    .pr(px(12.0))
                    .flex_row()
                    .items_center()
                    .justify_between()
                    .font_family(CHART_FONT)
                    .child(
                        view()
                            .flex_row()
                            .items_center()
                            .gap(px(6.0))
                            .text_color(|| theme().muted_foreground)
                            .child(category_glyph(glyph))
                            .child(text(label).text_size(px(13.0))),
                    )
                    .child(
                        view()
                            .flex_row()
                            .items_center()
                            .gap(px(8.0))
                            .child(copy_button(title, source.clone()))
                            .child(when(
                                || window().width.0 >= 768.0,
                                || view().w(px(1.0)).h(px(16.0)).bg(|| theme().border),
                            ))
                            .child(DialogTrigger::render(
                                dialog,
                                Button::new("View Code")
                                    .accessibility_label(format!("View code for {title}"))
                                    .variant(ButtonVariant::Outline)
                                    .size(ButtonSize::ExtraSmall)
                                    .radius(6.0)
                                    .style_with(|style| style.px(px(8.0)))
                                    .surface(),
                            )),
                    ),
            )
            .child(view().test_id("chart-gallery-card").child(chart))
            .child(
                DialogContent::new(dialog, DialogHeader::new(DialogTitle::new(title)))
                    .max_width(720.0)
                    .body(move || super::super::code_panel(source.clone(), "rust", true)),
            )
    }

    pub(super) fn into_chart(self) -> View {
        self.chart
    }
}

pub(super) fn daily_example(
    title: &'static str,
    plot_name: &'static str,
    kind: ChartKind,
) -> GalleryExample {
    let variant = if kind == ChartKind::Line {
        "Line"
    } else {
        "Bar"
    };
    GalleryExample::new(
        title,
        renderer!(daily_interactive),
        format!("daily_interactive({title:?}, {plot_name:?}, ChartKind::{variant})"),
        daily_interactive(title, plot_name, kind),
    )
}

fn copy_button(title: &'static str, source: SharedString) -> View {
    const COPY: &str = "M5.5 5h6a1.5 1.5 0 0 1 1.5 1.5v5A1.5 1.5 0 0 1 11.5 13h-6A1.5 1.5 0 0 1 4 11.5v-5A1.5 1.5 0 0 1 5.5 5z M2.5 9H2a1 1 0 0 1-1-1V2a1 1 0 0 1 1-1h6a1 1 0 0 1 1 1v1";
    let copied = signal(false);
    let label = SharedString::from(format!("Copy Rust source for {title}"));
    button()
        .variant(ButtonVariant::Ghost)
        .size(ButtonSize::IconExtraSmall)
        .accessibility_label(move || {
            if copied.get() {
                "Copied".into()
            } else {
                label.clone()
            }
        })
        .icon_start(dynamic(move || {
            icon(if copied.get() { "m2.5 7 3 3 6-6" } else { COPY }, false).size(px(14.0))
        }))
        .on_press(move || {
            let value = source.to_string();
            spawn(async move {
                copied.set(set_clipboard(value).await != ClipboardWrite::Failed);
            });
        })
}

fn category_glyph(path: &'static str) -> CanvasView {
    canvas(
        Painter::new()
            .scale(0.6, 0.6)
            .stroke_style_from_view(SvgPaint::CurrentColor)
            .line_width(2.0)
            .line_cap(LineCap::Round)
            .line_join(LineJoin::Round)
            .stroke_svg(path),
    )
    .size(px(14.4))
    .accessibility_elements_hidden(true)
}

fn category_icon(category: Category) -> (&'static str, &'static str) {
    // Lucide paths are covered by the icon licenses bundled with the site.
    match category {
        Category::Area => (
            "Area Chart",
            "M3 3v16a2 2 0 0 0 2 2h16 M7 11.207a.5.5 0 0 1 .146-.353l2-2a.5.5 0 0 1 .708 0l3.292 3.292a.5.5 0 0 0 .708 0l4.292-4.292a.5.5 0 0 1 .854.353V16a1 1 0 0 1-1 1H8a1 1 0 0 1-1-1z",
        ),
        Category::Bar => (
            "Bar Chart",
            "M3 3v16a2 2 0 0 0 2 2h16 M16 5h2a1 1 0 0 1 1 1v10a1 1 0 0 1-1 1h-2a1 1 0 0 1-1-1V6a1 1 0 0 1 1-1Z M8 8h2a1 1 0 0 1 1 1v7a1 1 0 0 1-1 1h-2a1 1 0 0 1-1-1V9a1 1 0 0 1 1-1Z",
        ),
        Category::Line => ("Line Chart", "M3 3v16a2 2 0 0 0 2 2h16 m19 9-5 5-4-4-3 3"),
        Category::Pie => (
            "Pie Chart",
            "M21 12c.552 0 1.005-.449.95-.998a10 10 0 0 0-8.953-8.951c-.55-.055-.998.398-.998.95v8a1 1 0 0 0 1 1z M21.21 15.89A10 10 0 1 1 8 2.83",
        ),
        Category::Radar => (
            "Radar Chart",
            "M21 16V8a2 2 0 0 0-1-1.73l-7-4a2 2 0 0 0-2 0l-7 4A2 2 0 0 0 3 8v8a2 2 0 0 0 1 1.73l7 4a2 2 0 0 0 2 0l7-4A2 2 0 0 0 21 16",
        ),
        Category::Radial => (
            "Radial Chart",
            "M19.07 4.93A10 10 0 0 0 6.99 3.34 M4 6h.01 M2.29 9.62a10 10 0 1 0 19.02-1.27 M16.24 7.76a6 6 0 1 0-8.01 8.91 M12 18h.01 M17.99 11.66a6 6 0 0 1-2.22 5.01 M14 12a2 2 0 1 1-4 0a2 2 0 1 1 4 0 m13.41 10.59 5.66-5.66",
        ),
        Category::Tooltip => (
            "Tooltip",
            "M13.97 15.76a3 3 0 0 1 1.8-1.8l5.71-2.08a1 1 0 0 0-.1-1.8l-17-7a1 1 0 0 0-1.3 1.3l7 17a1 1 0 0 0 1.86-.04z",
        ),
    }
}
