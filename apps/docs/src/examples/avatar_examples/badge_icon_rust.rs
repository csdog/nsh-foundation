use components::avatar::{Avatar, AvatarBadge, AvatarFallback, AvatarImage};
use nsh_core::prelude::*;
use nsh_icon::icon;
use nsh_icon_lucide::Lucide;

pub fn preview() -> impl IntoElement {
    Avatar::new("@pranathip")
        .image(AvatarImage::new(asset!("avatar-pranathip.png")))
        .fallback(AvatarFallback::new("PP"))
        .grayscale(true)
        .badge(AvatarBadge::new("New").icon(icon(Lucide::Plus).size(px(8.0))))
}
