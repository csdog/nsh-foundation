use components::context_menu::ContextMenu;
use components::context_menu::{ContextMenuItem, context_menu_separator, context_menu_submenu};
use nsh_base::theme;
use nsh_core::{element::LayoutDirection, prelude::*};

pub fn example() -> impl IntoElement {
    let status = signal("");
    let instruction = if is_desktop() {
        "Right click here"
    } else {
        "Long press here"
    };
    let action =
        move |label: &'static str| ContextMenuItem::new(label).on_select(move || status.set(label));
    let tools = context_menu_submenu(
        "More Tools",
        LayoutDirection::Ltr,
        [
            action("Save Page...").into_element(),
            action("Create Shortcut...").into_element(),
            action("Name Window...").into_element(),
            context_menu_separator().into_element(),
            action("Developer Tools").into_element(),
            context_menu_separator().into_element(),
            action("Delete").destructive().into_element(),
        ],
    );
    let trigger = view()
        .test_id("context-menu-submenu")
        .label(instruction)
        .w_full()
        .max_w(px(320.))
        .aspect_ratio(16. / 9.)
        .rounded(px(12.))
        .border(px(1.))
        .border_dashed()
        .border_color(move || theme().border)
        .items_center()
        .justify_center()
        .px_2()
        .child(text(instruction).text_sm().text_center());
    view()
        .w_full()
        .max_w(px(320.))
        .gap_2()
        .child(
            ContextMenu::new(trigger)
                .child(action("Copy").shortcut("⌘C"))
                .child(action("Cut").shortcut("⌘X"))
                .child(tools),
        )
        .child(when(
            move || !status.get().is_empty(),
            move || {
                text(move || format!("Selected in this preview: {}", status.get()))
                    .text_xs()
                    .text_color(move || theme().muted_foreground)
            },
        ))
}
