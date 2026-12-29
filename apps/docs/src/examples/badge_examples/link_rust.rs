use components::badge::Badge;
use nsh_core::prelude::*;
use nsh_icon::icon;
use nsh_icon_lucide::Lucide;

pub fn preview() -> impl IntoElement {
    Badge::new("Open Link")
        .href("https://ui.shadcn.com/docs/components/base/badge#link")
        .icon_end(icon(Lucide::ArrowUpRight).size(px(12.0)))
}
