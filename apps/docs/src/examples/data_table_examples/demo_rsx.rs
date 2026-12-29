use components::{
    button::{ButtonSize, ButtonVariant},
    data_table::{DataTable, DataTableColumn},
    dropdown_menu::*,
    rsx,
};
use nsh_core::{element::set_clipboard_text, prelude::*};
use nsh_icon::icon;
use nsh_icon_lucide::Lucide;

pub fn example() -> impl IntoElement {
    type Payment = (&'static str, &'static str);
    let rows = vec![
        ("m5gr84i9", "ken99@example.com"),
        ("3u1reuv4", "abe45@example.com"),
    ];
    let email = DataTableColumn::new("Email", 184.0, |row: &Payment| text(row.1))
        .flexible()
        .sortable(|a, b| a.1.cmp(b.1));
    let actions = DataTableColumn::new("", 48.0, |row: &Payment| {
        let id = row.0;
        let trigger = rsx! {
            <Button
                accessibilityLabel="Open menu"
                variant={ButtonVariant::Ghost}
                size={ButtonSize::IconExtraSmall}
                iconStart={icon(Lucide::Ellipsis)}
            />
        };
        DropdownMenu::new(
            DropdownMenuTrigger::render(trigger.surface()),
            DropdownMenuContent::new().align(Align::End).child(
                DropdownMenuItem::new("Copy payment ID").on_select(move || {
                    let _ = set_clipboard_text(id);
                }),
            ),
        )
    })
    .always_visible();
    rsx! {
        <Div class="w-full">
            {DataTable::new("Payments", rows, vec![email, actions])}
        </Div>
    }
}
