use components::{rsx, select::*};
use nsh_core::prelude::*;

pub fn example() -> impl IntoElement {
    rsx! {
        <Div>
            {
                Select::new(
                    "Theme",
                    SelectTrigger::new(SelectValue::new("Choose a theme")),
                    SelectContent::new()
                        .item(SelectItem::new("light", "Light"))
                        .item(SelectItem::new("dark", "Dark"))
                        .item(SelectItem::new("system", "System")),
                )
            }
        </Div>
    }
}
