use components::{input_group::*, rsx};
use nsh_core::prelude::*;
use nsh_icon::icon;
use nsh_icon_lucide::Lucide;

pub fn example() -> impl IntoElement {
    rsx! {
        <Div>
            {
                InputGroup::new(
                    input_group_input()
                        .label("Search")
                        .placeholder("Search..."),
                )
                .label("Search group")
                .addon(InputGroupAddon::new(InputGroupAlign::InlineStart).child(icon(Lucide::Search)))
                .addon(
                    InputGroupAddon::new(InputGroupAlign::InlineEnd)
                        .child(input_group_text("12 results")),
                )
            }
        </Div>
    }
}
