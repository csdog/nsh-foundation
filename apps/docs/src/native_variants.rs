//! Runnable source for cards that share their implementation with the Rust gallery.

use chrono::NaiveDate;
use components::{
    calendar::{Calendar, Matcher},
    data_table::{DataTable, DataTableColumn},
    scroll_area::ScrollArea,
};
use nsh_base::theme;
use nsh_core::{AccessibilityValue, element::watch_scroll, prelude::*};

use crate::{demo_source::DemoSource, docs::DocsPage, examples::*, tsx_examples::TsxExample};

include!("variant_tsx.in");

pub(crate) struct VariantSource {
    pub rust: DemoSource,
    pub rsx: DemoSource,
    pub tsx: TsxExample,
}

#[derive(Clone, PartialEq, Props)]
pub struct GalleryVariantProps {
    /// The ID of a component variant registered in the documentation app.
    pub variant: Prop<SharedString>,
}

/// Renders a specific Rust component example from the documentation app.
#[component]
pub fn GalleryVariant(props: GalleryVariantProps) -> impl IntoElement {
    dynamic(move || render(props.variant.get().as_str()).map(|render| render()))
}

macro_rules! variant_text {
    ("examples/code_block_examples/mod.rs") => {
        include_str!(concat!(env!("OUT_DIR"), "/code_block.rs"))
    };
    ("examples/trace_examples/mod.rs") => {
        include_str!(concat!(env!("OUT_DIR"), "/trace.rs"))
    };
    ("examples/typography_examples/mod.rs") => {
        include_str!(concat!(env!("OUT_DIR"), "/typography.rs"))
    };
    ("examples/input_examples/mod.rs") => {
        include_str!(concat!(env!("OUT_DIR"), "/input.rs"))
    };
    ("examples/input_group_examples/mod.rs") => {
        include_str!(concat!(env!("OUT_DIR"), "/input_group.rs"))
    };
    ("examples/toggle_group_examples/mod.rs") => {
        include_str!(concat!(env!("OUT_DIR"), "/toggle_group.rs"))
    };
    ("examples/tooltip_examples/mod.rs") => {
        include_str!(concat!(env!("OUT_DIR"), "/tooltip.rs"))
    };
    ($file:literal) => {
        include_str!($file)
    };
}

macro_rules! variant_rsx {
    ($file:tt, $body:expr, $rsx:literal) => {
        crate::demo_source::documented_example!(standalone, $rsx, example);
        const RSX: DemoSource = standalone::CODE;
    };
    ($file:tt, $body:expr) => {
        pub(super) fn rsx() -> AnyElement {
            let preview = $body;
            components::rsx! { <>{preview}</> }.into_element()
        }

        const RSX: DemoSource = DemoSource::compiled(
            concat!(
                "use components::rsx;\nuse nsh_core::prelude::*;\n\n",
                "pub fn example() -> impl IntoElement {\n",
                "    let preview = ",
                stringify!($body),
                ";\n",
                "    rsx! { <>{preview}</> }\n}\n\n",
                "mod sample {\n",
                variant_text!($file),
                "\n}\n",
            ),
            rsx,
        );
    };
}

macro_rules! gallery_variants {
    ($($page:ident $id:ident $title:literal => $module:path, $file:tt, $body:expr $(, rsx $rsx:literal)?;)*) => {
        $(
            mod $id {
                use super::*;
                use $module as sample;

                pub(super) fn rust() -> AnyElement {
                    IntoElement::into_element($body)
                }

                variant_rsx!($file, $body $(, $rsx)?);

                pub(super) const SOURCE: VariantSource = VariantSource {
                    rust: DemoSource::compiled(variant_text!($file), rust),
                    rsx: RSX,
                    tsx: TsxExample::gallery(stringify!($id), variant_tsx!($id)),
                };
            }
        )*

        pub(crate) const fn source(page: DocsPage, title: &str) -> Option<VariantSource> {
            match page {
                $(DocsPage::$page if crate::demo_source::same_label(title, $title) => Some($id::SOURCE),)*
                _ => None,
            }
        }

        fn render(id: &str) -> Option<fn() -> AnyElement> {
            match id {
                "baseline_calendar_booked" => Some(|| baseline_calendar_booked().into_element()),
                "baseline_chart_mobile_series" => Some(|| chart_examples::interactive_card()
                    .surface().test_id("chart-interactive-card").into_element()),
                "baseline_data_table_pagination" => Some(|| baseline_data_table_pagination().into_element()),
                "baseline_message_scroller_opening_start" => Some(|| {
                    message_scroller_examples::opening_position_card(|card| card.test_id("message-scroller-opening-card"))
                        .into_element()
                }),
                "baseline_resizable_handle" => Some(|| {
                    resizable_examples::handle().test_id("baseline-resizable-frame").into_element()
                }),
                "baseline_scroll_area_touch" => Some(|| baseline_scroll_area_touch().into_element()),
                "baseline_carousel_nested" => Some(|| carousel_examples::nested_baseline().into_element()),
                "baseline_input_mobile_focus" => Some(|| input_examples::mobile_focus_baseline().into_element()),
                "baseline_textarea_disabled" => Some(|| textarea_examples::disabled().into_element()),
                "baseline_textarea_invalid" => Some(|| textarea_examples::invalid().into_element()),
                "baseline_sheet_motion" => Some(|| crate::native_examples::sheet_example::example().into_element()),
                $(stringify!($id) => Some($id::rust),)*
                _ => None,
            }
        }
    };
}

include!("gallery_variants.in");

fn baseline_calendar_booked() -> impl IntoElement {
    let selected = NaiveDate::from_ymd_opt(2025, 3, 14).unwrap();
    let booked = NaiveDate::from_ymd_opt(2025, 3, 15).unwrap();
    Calendar::new()
        .default_value(selected)
        .disabled(Matcher::range(Some(booked), Some(booked)))
}

fn baseline_data_table_pagination() -> impl IntoElement {
    let columns = vec![
        DataTableColumn::new("Invoice", 96.0, |row: &(&str, &str)| text(row.0).text_sm())
            .flexible(),
        DataTableColumn::new("Status", 96.0, |row: &(&str, &str)| text(row.1).text_sm()),
    ];
    view().w_full().max_w(px(320.0)).child(
        DataTable::new(
            "Invoices",
            vec![
                ("INV-001", "Paid"),
                ("INV-002", "Pending"),
                ("INV-003", "Overdue"),
            ],
            columns,
        )
        .page_size(2),
    )
}

fn baseline_scroll_area_touch() -> ScrollArea {
    let viewport = element_ref();
    let native_metrics = signal(None::<ScrollEvent>);
    let observes_native_scroll = cfg!(any(target_os = "android", target_os = "ios"));
    if observes_native_scroll {
        watch_scroll(
            move || viewport.node(),
            move |event| native_metrics.set(Some(*event)),
        );
    }
    let tags = view()
        .w_full()
        .flex_shrink_0()
        .p(px(12.0))
        .when(observes_native_scroll, |tags| {
            tags.test_id("scroll-area-touch-observer")
                .accessibility_value(move || {
                    native_metrics.get().map(|event| AccessibilityValue {
                        text: Some(
                            format!(
                                "[{},{},{}]",
                                event.offset.y.0, event.size.height.0, event.content_size.height.0
                            )
                            .into(),
                        ),
                        ..Default::default()
                    })
                })
        })
        .children((1..=7).rev().map(|number| {
            view()
                .test_id(&format!("scroll-area-tag-{number}"))
                .h(px(32.0))
                .flex_shrink_0()
                .justify_center()
                .border_b(px(1.0))
                .border_color(|| theme().border)
                .child(text(format!("v1.2.0-beta.{number}")).text_sm())
        }));
    ScrollArea::new("Tags", tags)
        .height(192.0)
        .viewport_ref(viewport)
}
