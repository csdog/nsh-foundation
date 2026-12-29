use components::rsx;
use nsh_core::prelude::*;
use nsh_icon::icon;
use nsh_icon_lucide::Lucide;

pub fn example() -> impl IntoElement {
    rsx! {
        <Avatar name="@pranathip" src={asset!("avatar-pranathip.png")} grayscale>
            <AvatarFallback>PP</AvatarFallback>
            <AvatarBadge status="New" icon={icon(Lucide::Plus).size(px(8.0))} />
        </Avatar>
    }
}
