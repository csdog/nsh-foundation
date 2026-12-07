use components::{combobox::*, rsx};
use nsh_core::prelude::*;

pub fn example() -> impl IntoElement {
    rsx! {
        <Div>
            {
                Combobox::new(
                    "Choose a framework",
                    [
                        ComboboxItem::new("rust", "Rust"),
                        ComboboxItem::new("swift", "Swift"),
                    ],
                )
            }
        </Div>
    }
}
