use components::{rsx, toggle::ToggleVariant, toggle_group::*};
use nsh_core::prelude::*;
use nsh_icon::icon;
use nsh_icon_lucide::Lucide;

pub fn example() -> impl IntoElement {
    rsx! {
        <Div>
            {
                ToggleGroup::new("Text formatting")
                    .variant(ToggleVariant::Outline)
                    .multiple(true)
                    .items([
                        ToggleGroupItem::new("bold", "Toggle bold").content(icon(Lucide::Bold)),
                        ToggleGroupItem::new("italic", "Toggle italic").content(icon(Lucide::Italic)),
                        ToggleGroupItem::new("strikethrough", "Toggle strikethrough")
                            .content(icon(Lucide::Underline)),
                    ])
            }
        </Div>
    }
}
