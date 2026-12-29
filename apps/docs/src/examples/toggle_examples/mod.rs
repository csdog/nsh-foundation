use nsh_core::{
    AccessibilityState, SvgPaint,
    canvas::{LineCap, LineJoin},
    prelude::*,
};
use nsh_icon_lucide::Lucide;
use nsh_icon_tabler::Tabler;

use components::{
    button::{Button, ButtonSize, ButtonVariant},
    direction::{Direction, DirectionProvider},
    toggle::{Toggle, ToggleSize, ToggleVariant},
};

pub(crate) fn icon(path: &'static str, filled: bool) -> CanvasView {
    let painter = Painter::new()
        .stroke_style_from_view(SvgPaint::CurrentColor)
        .fill_style_from_view(SvgPaint::CurrentColor)
        .line_width(1.35)
        .line_cap(LineCap::Round)
        .line_join(LineJoin::Round);
    let painter = if filled {
        painter.fill_svg(path)
    } else {
        painter
    };
    canvas(painter.stroke_svg(path)).size(px(16.0))
}

fn bookmark(label: &'static str) -> Toggle {
    Toggle::new(label)
        .label("Toggle bookmark")
        .variant(ToggleVariant::Outline)
        .size(ToggleSize::Small)
        .icon(|pressed| {
            dynamic(move || {
                if pressed.get() {
                    nsh_icon::icon(Tabler::BookmarkFilled).test_id("bookmark-filled")
                } else {
                    nsh_icon::icon(Lucide::Bookmark).test_id("bookmark-outline")
                }
            })
        })
}

pub fn demo() -> Toggle {
    bookmark("Bookmark")
}

fn options() -> View {
    view().flex_row().flex_wrap().items_center().gap_2()
}

pub fn outline() -> View {
    options()
        .child(
            Toggle::new("Italic")
                .label("Toggle italic")
                .variant(ToggleVariant::Outline)
                .icon(|_| nsh_icon::icon(Lucide::Italic)),
        )
        .child(
            Toggle::new("Bold")
                .label("Toggle bold")
                .variant(ToggleVariant::Outline)
                .icon(|_| nsh_icon::icon(Lucide::Bold)),
        )
}

pub fn with_text() -> Toggle {
    Toggle::new("Italic")
        .label("Toggle italic")
        .icon(|_| nsh_icon::icon(Lucide::Italic))
}

pub fn sizes() -> View {
    options().children(
        [
            (ToggleSize::Small, "Small", "Toggle small"),
            (ToggleSize::Default, "Default", "Toggle default"),
            (ToggleSize::Large, "Large", "Toggle large"),
        ]
        .map(|(size, text, label)| {
            Toggle::new(text)
                .label(label)
                .size(size)
                .variant(ToggleVariant::Outline)
        }),
    )
}

pub fn disabled() -> View {
    options()
        .child(
            Toggle::new("Disabled")
                .label("Toggle disabled")
                .disabled(true),
        )
        .child(
            Toggle::new("Disabled")
                .label("Toggle disabled outline")
                .variant(ToggleVariant::Outline)
                .disabled(true),
        )
}

pub fn rtl() -> View {
    let language = signal(1_usize);
    let pressed = signal(false);
    let translations = [
        ("English", Direction::Ltr, "Bookmark"),
        ("Arabic", Direction::Rtl, "إشارة مرجعية"),
        ("Hebrew", Direction::Rtl, "סימנייה"),
    ];
    view()
        .gap_4()
        .items_center()
        .child(
            options()
                .justify_center()
                .children(translations.into_iter().enumerate().map(
                    move |(index, (name, _, _))| {
                        Button::new(name)
                            .variant(ButtonVariant::Outline)
                            .size(ButtonSize::Small)
                            .surface()
                            .accessibility_state(move || AccessibilityState {
                                selected: language.get() == index,
                                ..Default::default()
                            })
                            .on_press(move || language.set(index))
                    },
                )),
        )
        .child(dynamic(move || {
            let (_, direction, label) = translations[language.get()];
            DirectionProvider::new(direction, move || {
                bookmark(label)
                    .pressed(pressed)
                    .on_change(move |next| pressed.set(next))
            })
        }))
}
