use components::{
    button::{Button, ButtonSize, ButtonVariant},
    button_group::{ButtonGroup, ButtonGroupOrientation},
};
use nsh_core::prelude::*;
use nsh_icon::icon;
use nsh_icon_lucide::Lucide;

pub fn preview() -> impl IntoElement {
    let volume = signal(5_i32);
    let control = |label, symbol: nsh_icon::Icon, change: i32| {
        Button::new(label)
            .variant(ButtonVariant::Outline)
            .size(ButtonSize::Icon)
            .icon_start(icon(symbol))
            .on_press(move || {
                volume.update(|value| *value = (*value + change).clamp(0, 10));
            })
    };
    view()
        .items_center()
        .gap_2()
        .child(
            ButtonGroup::new("Media controls")
                .orientation(ButtonGroupOrientation::Vertical)
                .child(control("Increase volume", Lucide::Plus, 1))
                .child(control("Decrease volume", Lucide::Minus, -1)),
        )
        .child(text(move || format!("Volume {}", volume.get())).text_xs())
}
