use components::badge::{Badge, BadgeVariant};
use nsh_core::element::LayoutDirection;
use nsh_core::prelude::*;
use nsh_icon::icon;
use nsh_icon_lucide::Lucide;

pub fn preview() -> impl IntoElement {
    view()
        .flex_row()
        .flex_wrap()
        .gap_2()
        .direction(LayoutDirection::Rtl)
        .child(Badge::new("شارة"))
        .child(Badge::new("ثانوي").variant(BadgeVariant::Secondary))
        .child(Badge::new("مدمر").variant(BadgeVariant::Destructive))
        .child(Badge::new("مخطط").variant(BadgeVariant::Outline))
        .child(
            Badge::new("متحقق")
                .variant(BadgeVariant::Secondary)
                .icon_start(icon(Lucide::BadgeCheck).size(px(12.0))),
        )
        .child(
            Badge::new("إشارة مرجعية")
                .variant(BadgeVariant::Outline)
                .icon_end(icon(Lucide::Bookmark).size(px(12.0))),
        )
}
