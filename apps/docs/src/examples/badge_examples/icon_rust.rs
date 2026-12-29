use components::badge::{Badge, BadgeVariant};
use nsh_core::prelude::*;
use nsh_icon::icon;
use nsh_icon_lucide::Lucide;

pub fn preview() -> impl IntoElement {
    view()
        .flex_row()
        .flex_wrap()
        .gap_2()
        .child(
            Badge::new("Verified")
                .variant(BadgeVariant::Secondary)
                .icon_start(icon(Lucide::BadgeCheck).size(px(12.0))),
        )
        .child(
            Badge::new("Bookmark")
                .variant(BadgeVariant::Outline)
                .icon_end(icon(Lucide::Bookmark).size(px(12.0))),
        )
}
