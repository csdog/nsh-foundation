use components::{
    button::{Button, ButtonSize, ButtonVariant, button},
    chart::ChartKind,
    dialog::{Dialog, DialogContent, DialogHeader, DialogTitle, DialogTrigger},
};
use nsh_base::theme;
use nsh_core::{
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
                            .child(icon(glyph, false).size(px(14.0)))
                            .child(text(label).text_xs()),
                    )
                    .child(
                        view()
                            .flex_row()
                            .items_center()
                            .gap(px(8.0))
                            .child(copy_button(title, source.clone()))
                            .child(when(
                                || window().width.0 >= 640.0,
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

fn category_icon(category: Category) -> (&'static str, &'static str) {
    match category {
        Category::Area => ("Area Chart", "M2 2v12h12M3 12l4-5 3 2 4-5v8Z"),
        Category::Bar => ("Bar Chart", "M2 2v12h12M5 10V7m3 3V4m3 6V6"),
        Category::Line => ("Line Chart", "M2 2v12h12M4 10l3-3 3 2 4-4"),
        Category::Pie => (
            "Pie Chart",
            "M8 2a6 6 0 1 0 6 6H8V2Zm2 0v4h4a6 6 0 0 0-4-4Z",
        ),
        Category::Radar => ("Radar Chart", "M8 1.5l5.6 3.25v6.5L8 14.5l-5.6-3.25v-6.5Z"),
        Category::Radial => ("Radial Chart", "M8 2a6 6 0 1 1-6 6m6-3a3 3 0 1 1-3 3"),
        Category::Tooltip => ("Tooltip", "m2.5 2.5 11 4.5-5 1.5-1.5 5Z"),
    }
}
