use nsh_core::element::palette;
use nsh_core::{
    SvgPaint,
    canvas::{LineCap, LineJoin},
    prelude::*,
};

use crate::theme::theme;

/// A decorative downward chevron sized in logical pixels.
pub fn chevron_down(size: f32) -> CanvasView {
    line_icon("M6 9l6 6 6-6", size)
}

pub(crate) fn line_icon(path: &'static str, size: f32) -> CanvasView {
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

#[derive(Clone, Copy, PartialEq, Eq)]
pub enum Variant {
    Primary,
    Destructive,
    Secondary,
    Outline,
    Ghost,
}

pub fn button(label: &'static str, variant: Variant, press: impl Fn() + 'static) -> View {
    button_surface(label, variant).on_press(press)
}

pub fn button_surface(label: &'static str, variant: Variant) -> View {
    button_container(variant).label(label).child(
        text(label)
            .text_sm()
            .font_weight(FontWeight::MEDIUM)
            .text_color(move || match variant {
                Variant::Primary => theme().primary_foreground,
                Variant::Destructive => palette::WHITE.into(),
                _ => theme().foreground,
            }),
    )
}

pub(crate) fn button_container(variant: Variant) -> View {
    view()
        .role(AccessibilityRole::Button)
        .cursor_pointer()
        .h(px(36.0))
        .px_3()
        .flex_shrink_0()
        .justify_center()
        .items_center()
        .rounded(px(8.0))
        .border(px(1.0))
        .border_color(move || match variant {
            Variant::Outline => theme().border,
            _ => transparent_black().into(),
        })
        .bg(move || match variant {
            Variant::Primary => theme().primary,
            Variant::Destructive => theme().destructive,
            Variant::Secondary => theme().secondary,
            _ => transparent_black().into(),
        })
        .hover(|style| style.opacity(0.78))
        .active(|style| style.opacity(0.62))
        .focus_visible(|style| style.outline(px(2.0)).outline_color(|| theme().ring))
}

pub fn muted(label: impl IntoReactive<SharedString>) -> Text {
    text(label)
        .text_sm()
        .text_color(move || theme().muted_foreground)
}

pub fn heading(label: impl IntoReactive<SharedString>) -> Text {
    text(label)
        .role(AccessibilityRole::Header)
        .text_lg()
        .font_weight(FontWeight::SEMIBOLD)
}
