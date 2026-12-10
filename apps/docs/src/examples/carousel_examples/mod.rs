use std::time::Duration;

use components::{
    button::{Button, ButtonSize, ButtonVariant},
    card::{Card, CardContent},
    carousel::{Carousel, CarouselContent, CarouselItem, CarouselNext, CarouselPrevious},
};
use nsh_base::theme;
use nsh_core::{AccessibilityState, element::LayoutDirection, geometry::Axis, prelude::*};

const SLIDES: u32 = 5;

pub fn demo() -> impl IntoElement {
    frame(horizontal("Slide gallery", 16.0, || 1.0))
}

pub fn sizes() -> impl IntoElement {
    frame(horizontal("Responsive sizes", 16.0, responsive_basis))
}

pub fn spacing() -> impl IntoElement {
    frame(horizontal("Custom spacing", 4.0, responsive_basis))
}

pub fn orientation() -> impl IntoElement {
    frame(
        Carousel::new("Vertical carousel")
            .orientation(Axis::Vertical)
            .previous(CarouselPrevious::new())
            .content(numbered(Axis::Vertical, 8.0, || 0.5, false))
            .next(CarouselNext::new()),
    )
}

pub(crate) fn nested_baseline() -> impl IntoElement {
    let index = signal(1);
    let outer_offset = signal(0_i32);
    let outer_peak = signal(0_i32);
    let mut content = CarouselContent::new().height(210.0);
    for (i, name) in ["Mountain", "Coast", "Forest", "Lake"]
        .into_iter()
        .enumerate()
    {
        let shaded = i % 2 == 0;
        let slide = view()
            .relative()
            .flex_1()
            .items_center()
            .justify_center()
            .bg(move || {
                if shaded {
                    theme().primary
                } else {
                    theme().muted
                }
            })
            .child(text(name).text_3xl().text_color(move || {
                if shaded {
                    theme().primary_foreground
                } else {
                    theme().muted_foreground
                }
            }))
            .child((name == "Forest").then(|| {
                // A visible anchor that moves with this slide, outside the track sampling strip.
                let anchor = view()
                    .absolute()
                    .right(px(20.0))
                    .w(px(24.0))
                    .h(px(10.0))
                    .bg(rgb(0xff00ff));
                if platform_name() == "ios" {
                    // iOS scroll momentum can clip the top of the slide under the header.
                    anchor.bottom(px(28.0))
                } else {
                    anchor.top(px(28.0))
                }
            }));
        content = content.item(CarouselItem::new(slide));
    }

    view()
        .flex_1()
        .test_id("nested-carousel-surface")
        .bg(move || theme().background)
        .pt(|| safe_area().top)
        .pb(|| safe_area().bottom)
        .child(
            text(move || {
                format!(
                    "Slide {} · Page y {} · Peak {}",
                    index.get() + 1,
                    outer_offset.get(),
                    outer_peak.get()
                )
            })
            .test_id("nested-carousel-metrics")
            .px_4()
            .py_4(),
        )
        .child(
            scroll()
                .flex_1()
                .min_h(px(0.0))
                .on_scroll(move |event: &ScrollEvent| {
                    let y = event.offset.y.0.round() as i32;
                    outer_offset.set(y);
                    outer_peak.set(outer_peak.get_untracked().max(y.abs()));
                })
                .child(
                    view()
                        .w_full()
                        .px_4()
                        .gap_2()
                        .child(
                            view()
                                .h(px(180.0))
                                .items_center()
                                .justify_center()
                                .test_id("nested-carousel-page-gesture")
                                .child(text("Scroll page")),
                        )
                        .child(
                            Carousel::new("Nested vertical carousel")
                                .orientation(Axis::Vertical)
                                .index(index)
                                .content(content)
                                .surface()
                                .test_id("nested-carousel-viewport"),
                        )
                        .child(view().h(px(900.0)).child(text("Page content"))),
                ),
        )
}

pub fn api() -> impl IntoElement {
    let index = signal(0);
    view()
        .w_full()
        .items_center()
        .gap_2()
        .child(frame(
            horizontal("Controlled slides", 4.0, || 1.0).index(index),
        ))
        .child(
            text(move || format!("Slide {} of {SLIDES}", index.get() + 1))
                .text_sm()
                .text_color(move || theme().muted_foreground),
        )
}

pub fn autoplay() -> impl IntoElement {
    frame(
        horizontal("Autoplay slides", 16.0, || 1.0)
            .looping(true)
            .autoplay(Duration::from_secs(2)),
    )
}

pub fn rtl() -> impl IntoElement {
    let selection = signal(1);
    let mut controls = view().flex_row().flex_wrap().justify_center().gap_1();
    for (index, name) in ["English", "العربية", "עברית"].into_iter().enumerate() {
        controls = controls.child(
            Button::new(name)
                .size(ButtonSize::Small)
                .variant(ButtonVariant::Outline)
                .on_press(move || selection.set(index))
                .accessibility_state(move || AccessibilityState {
                    selected: selection.get() == index,
                    ..Default::default()
                })
                .style_when(
                    move || selection.get() == index,
                    |style| style.bg(theme().muted),
                ),
        );
    }
    view()
        .w_full()
        .items_center()
        .gap_4()
        .child(controls)
        .child(dynamic(move || {
            let language = selection.get();
            let direction = if language == 0 {
                LayoutDirection::Ltr
            } else {
                LayoutDirection::Rtl
            };
            let (previous, next) = match language {
                1 => ("الشريحة السابقة", "الشريحة التالية"),
                2 => ("השקופית הקודמת", "השקופית הבאה"),
                _ => ("Previous slide", "Next slide"),
            };
            frame(
                Carousel::new("Localized slide gallery")
                    .direction(direction)
                    .previous(CarouselPrevious::new().label(previous))
                    .content(numbered(Axis::Horizontal, 16.0, || 1.0, language == 1))
                    .next(CarouselNext::new().label(next)),
            )
        }))
}

fn frame(carousel: Carousel) -> View {
    carousel.surface().max_w(move || {
        let width = window().width.0;
        px(if width >= 768.0 {
            472.0
        } else if width >= 640.0 {
            408.0
        } else {
            280.0
        })
    })
}

fn horizontal(label: &'static str, gap: f32, basis: impl Fn() -> f32 + Copy + 'static) -> Carousel {
    Carousel::new(label)
        .previous(CarouselPrevious::new())
        .content(numbered(Axis::Horizontal, gap, basis, false))
        .next(CarouselNext::new())
}

fn responsive_basis() -> f32 {
    if window().width.0 >= 1024.0 {
        1.0 / 3.0
    } else {
        0.5
    }
}

fn numbered(
    axis: Axis,
    gap: f32,
    basis: impl Fn() -> f32 + Copy + 'static,
    arabic: bool,
) -> CarouselContent {
    let mut content = CarouselContent::new().spacing(gap);
    for index in 1..=SLIDES {
        let numeral = if arabic {
            char::from_u32('٠' as u32 + index)
                .unwrap_or('٠')
                .to_string()
        } else {
            index.to_string()
        };
        let panel = view()
            .items_center()
            .justify_center()
            .when(axis == Axis::Horizontal, |panel| panel.aspect_ratio(1.0))
            .when(axis == Axis::Vertical, |panel| panel.h(px(88.0)))
            .child(text(numeral).text_3xl().font_weight(FontWeight::SEMIBOLD));
        let card = Card::new().spacing(0.0).content(CardContent::new(panel));
        content = content.item(CarouselItem::new(card).basis(basis));
    }
    content
}

use crate::demo_source::documented_example;

documented_example!(composition_rust, "composition_rust.rs");
documented_example!(composition_rsx, "composition_rsx.rs");
