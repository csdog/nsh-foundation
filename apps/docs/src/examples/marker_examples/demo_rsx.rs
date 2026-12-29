use components::{marker::*, rsx, spinner::Spinner};
use nsh_core::prelude::*;
use nsh_icon_lucide::{Lucide, icon};

pub fn example() -> impl IntoElement {
    rsx! {
        <Div class="w-full max-w-sm gap-8 py-12">
            {Marker::new(MarkerContent::new("Switched to a new branch"))
                .icon(MarkerIcon::new(icon(Lucide::GitBranch)))}
            {Marker::new(MarkerContent::new("Thinking...").shimmer())
                .status()
                .icon(MarkerIcon::new(Spinner::new().size(14.0).decorative()))}
            {Marker::new(MarkerContent::new("Conversation compacted"))
                .variant(MarkerVariant::Separator)}
            {Marker::new(MarkerContent::new("Explored 4 files"))
                .icon(MarkerIcon::new(icon(Lucide::Search)))}
        </Div>
    }
}
