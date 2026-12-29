use components::button::{Button, ButtonSize, ButtonVariant};
use components::button_group::ButtonGroup;
use nsh_base::{menu, menu_item, menu_separator, submenu, theme};
use nsh_core::prelude::*;
use nsh_icon::icon;
use nsh_icon_lucide::Lucide;

pub fn preview() -> impl IntoElement {
    let status = signal("");
    let label = signal("Personal");
    let outline = |name| Button::new(name).variant(ButtonVariant::Outline);
    let item = move |name: &'static str, symbol: nsh_icon::Icon| {
        menu_item()
            .accessibility_label(name)
            .px_2()
            .py_1()
            .rounded(px(6.0))
            .hover(|s| s.bg(theme().muted))
            .focus(|s| s.bg(theme().muted))
            .flex_row()
            .items_center()
            .gap_2()
            .child(icon(symbol))
            .on_select(move || status.set(name))
            .child(text(name).text_sm().text_color(move || {
                if name == "Trash" {
                    theme().destructive
                } else {
                    theme().popover_foreground
                }
            }))
    };
    let radio = move |name: &'static str| {
        menu_item()
            .accessibility_label(name)
            .role(AccessibilityRole::MenuItemRadio)
            .checked(move || Some(label.get() == name))
            .px_2()
            .py_1()
            .rounded(px(6.0))
            .hover(|s| s.bg(theme().muted))
            .focus(|s| s.bg(theme().muted))
            .on_select(move || {
                label.set(name);
                status.set(name);
            })
            .child(text(name).text_sm())
    };
    let more = move |join: components::button_group::ButtonGroupJoin| {
        menu()
            .align(Align::End)
            .offset(px(5.0))
            .margin(px(8.0))
            .popup_class("w-40 p-1 bg-popover text-popover-foreground rounded-xl border shadow-md")
            .trigger(
                join.apply(
                    outline("More Options")
                        .size(ButtonSize::Icon)
                        .icon_start(icon(Lucide::Ellipsis))
                        .surface(),
                ),
            )
            .child(item("Mark as Read", Lucide::MailCheck))
            .child(item("Archive", Lucide::Archive))
            .child(separator())
            .child(item("Snooze", Lucide::Clock))
            .child(item("Add to Calendar", Lucide::CalendarPlus))
            .child(item("Add to List", Lucide::ListFilter))
            .child(
                submenu()
                    .trigger(
                        view()
                            .flex_row()
                            .items_center()
                            .gap_2()
                            .px_2()
                            .py_1()
                            .child(icon(Lucide::Tag))
                            .child(text("Label As…").text_sm()),
                    )
                    .child(radio("Personal"))
                    .child(radio("Work"))
                    .child(radio("Other")),
            )
            .child(separator())
            .child(item("Trash", Lucide::Trash))
    };

    view()
        .items_center()
        .gap_2()
        .child(
            view()
                .flex_row()
                .gap_2()
                .child(when(
                    || window().width.0 >= 640.0,
                    move || {
                        outline("Go Back")
                            .size(ButtonSize::Icon)
                            .icon_start(icon(Lucide::ArrowLeft))
                            .on_press(move || status.set("Go Back"))
                    },
                ))
                .child(
                    ButtonGroup::new("Message actions")
                        .separate(
                            ButtonGroup::new("Archive and report")
                                .child(outline("Archive").on_press(move || status.set("Archive")))
                                .child(outline("Report").on_press(move || status.set("Report"))),
                        )
                        .separate(
                            ButtonGroup::new("Snooze and more")
                                .child(outline("Snooze").on_press(move || status.set("Snooze")))
                                .control(more),
                        ),
                ),
        )
        .child(when(
            move || !status.get().is_empty(),
            move || text(move || format!("Selected in this preview: {}", status.get())).text_xs(),
        ))
}

fn separator() -> impl IntoElement {
    menu_separator()
        .h(px(1.0))
        .my_1()
        .bg(move || theme().border)
}
