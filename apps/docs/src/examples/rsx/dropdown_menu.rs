use components::{dropdown_menu::*, rsx};
use nsh_core::prelude::*;

pub fn example() -> impl IntoElement {
    rsx! {
        <Div>
            {
                DropdownMenu::new(
                    DropdownMenuTrigger::new("Open"),
                    DropdownMenuContent::new().child(DropdownMenuItem::new("Profile")),
                )
            }
        </Div>
    }
}
