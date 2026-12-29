use components::context_menu::{
    ContextMenuItem, context_menu_label, context_menu_separator, context_menu_submenu,
};
use components::rsx;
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
    let bookmarks = signal(true);
    let full_urls = signal(false);
    let person = signal("pedro");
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
    let feedback = when(
        move || !status.get().is_empty(),
        move || {
            text(move || format!("Selected in this preview: {}", status.get()))
                .text_xs()
                .text_color(move || theme().muted_foreground)
        },
    );
    rsx! {
        <Div class="w-full max-w-80 gap-2">
            <ContextMenu>
                <ContextMenuTrigger accessibilityLabel={instruction}
                    class="w-full max-w-80 aspect-video rounded-xl border border-dashed border-border items-center justify-center px-2">
                    <Text class="text-sm text-center">{text(instruction)}</Text>
                </ContextMenuTrigger>
                <ContextMenuItem shortcut="⌘[" onSelect={move || status.set("Back")}>Back</ContextMenuItem>
                <ContextMenuItem shortcut="⌘]" disabled={true}>Forward</ContextMenuItem>
                <ContextMenuItem shortcut="⌘R" onSelect={move || status.set("Reload")}>Reload</ContextMenuItem>
                {tools.into_element()}
                {context_menu_separator()}
                <ContextMenuItem checkbox={move || bookmarks.get()}
                    onSelect={move || bookmarks.update(|on| *on = !*on)}>Show Bookmarks</ContextMenuItem>
                <ContextMenuItem checkbox={move || full_urls.get()}
                    onSelect={move || full_urls.update(|on| *on = !*on)}>Show Full URLs</ContextMenuItem>
                {context_menu_separator()}
                {context_menu_label("People", LayoutDirection::Ltr)}
                <ContextMenuItem radio={move || person.get() == "pedro"}
                    onSelect={move || person.set("pedro")}>Pedro Duarte</ContextMenuItem>
                <ContextMenuItem radio={move || person.get() == "colm"}
                    onSelect={move || person.set("colm")}>Colm Tuite</ContextMenuItem>
            </ContextMenu>
            {feedback.into_element()}
        </Div>
    }
}
