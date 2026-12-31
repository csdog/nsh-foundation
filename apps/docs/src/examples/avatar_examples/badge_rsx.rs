use nsh_core::element::palette;
use components::rsx;
use nsh_core::prelude::*;

pub fn example() -> impl IntoElement {
    rsx! {
        <Avatar name="@shadcn" src={asset!("avatar-shadcn.jpg")}>
            <AvatarFallback>CN</AvatarFallback>
            <AvatarBadge status="Online" color={AdaptiveColor::new(palette::GREEN.shade(600), palette::GREEN.shade(800))} />
        </Avatar>
    }
}
