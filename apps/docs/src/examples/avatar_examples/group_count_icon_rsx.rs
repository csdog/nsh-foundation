use components::{avatar::AvatarGroupCount, rsx};
use nsh_core::prelude::*;
use nsh_icon::icon;
use nsh_icon_lucide::Lucide;

pub fn example() -> impl IntoElement {
    rsx! {
        <AvatarGroup
            count={AvatarGroupCount::new("3 more people", icon(Lucide::Plus).size(px(14.0)))}
        >
            <Avatar name="@shadcn" src={asset!("avatar-shadcn.jpg")} grayscale>
                <AvatarFallback>CN</AvatarFallback>
            </Avatar>
            <Avatar name="@maxleiter" src={asset!("avatar-maxleiter.png")} grayscale>
                <AvatarFallback>LR</AvatarFallback>
            </Avatar>
            <Avatar name="@evilrabbit" src={asset!("avatar-evilrabbit.png")} grayscale>
                <AvatarFallback>ER</AvatarFallback>
            </Avatar>
        </AvatarGroup>
    }
}
