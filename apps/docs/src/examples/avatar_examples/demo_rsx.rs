use nsh_core::element::palette;
use components::{avatar::AvatarGroupCount, rsx};
use nsh_core::prelude::*;

pub fn example() -> impl IntoElement {
    rsx! {
        <Div style={|style| style.flex_row().items_center().gap_4()}>
            <Avatar name="@shadcn" src={asset!("avatar-shadcn.jpg")}>
                <AvatarFallback>CN</AvatarFallback>
            </Avatar>
            <Avatar name="@evilrabbit" src={asset!("avatar-evilrabbit.png")}>
                <AvatarFallback>ER</AvatarFallback>
                <AvatarBadge status="Online" color={AdaptiveColor::new(palette::GREEN.shade(600), palette::GREEN.shade(800))} />
            </Avatar>
            <AvatarGroup
                count={AvatarGroupCount::new("3 more people", text("+3").text_sm())}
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
        </Div>
    }
}
