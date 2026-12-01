use components::button::Button;
use nsh_core::prelude::*;

pub fn preview() -> impl IntoElement {
    let presses = signal(0u32);
    view()
        .items_center()
        .gap_2()
        .child(
            view()
                .flex_row()
                .gap_2()
                .child(Button::new("Button").on_press(move || presses.update(|count| *count += 1)))
                .child(Button::new("Unavailable").disabled(true)),
        )
        .child(when(
            move || presses.get() > 0,
            move || text(move || format!("Pressed {}", presses.get())).text_xs(),
        ))
}
