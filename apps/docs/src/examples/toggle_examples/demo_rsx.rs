use components::{rsx, toggle::*};
use nsh_core::prelude::*;
use nsh_icon::icon;
use nsh_icon_lucide::Lucide;
use nsh_icon_tabler::Tabler;

pub fn example() -> impl IntoElement {
    rsx! {
        <Div>
            {
                Toggle::new("Bookmark")
                    .label("Toggle bookmark")
                    .variant(ToggleVariant::Outline)
                    .size(ToggleSize::Small)
                    .icon(|pressed| icon(move || {
                        if pressed.get() { Tabler::BookmarkFilled } else { Lucide::Bookmark }
                    }))
            }
        </Div>
    }
}
