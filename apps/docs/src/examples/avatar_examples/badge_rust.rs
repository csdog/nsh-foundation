use nsh_core::element::palette;
use components::avatar::{Avatar, AvatarBadge, AvatarFallback, AvatarImage};
use nsh_core::prelude::*;

pub fn preview() -> impl IntoElement {
    Avatar::new("@shadcn")
        .image(AvatarImage::new(asset!("avatar-shadcn.jpg")))
        .fallback(AvatarFallback::new("CN"))
        .badge(AvatarBadge::new("Online").color(AdaptiveColor::new(palette::GREEN.shade(600), palette::GREEN.shade(800))))
}
