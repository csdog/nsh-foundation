use components::button::button;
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
                .child(
                    button()
                        .child(
                            text("Button")
                                .truncate()
                                .font_weight(FontWeight::MEDIUM)
                                .text_sm(),
                        )
                        .on_press(move || presses.update(|count| *count += 1)),
                )
                .child(
                    button()
                        .disabled(true)
                        .child(
                            text("Unavailable")
                                .truncate()
                                .font_weight(FontWeight::MEDIUM)
                                .text_sm(),
                        )
                        .on_press(move || presses.update(|count| *count += 1)),
                ),
        )
        .child(when(
            move || presses.get() > 0,
            move || text(move || format!("Pressed {}", presses.get())).text_xs(),
        ))
}
