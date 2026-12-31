use nsh_core::element::palette;
use components::avatar::{
    Avatar, AvatarBadge, AvatarFallback, AvatarGroup, AvatarGroupCount, AvatarImage,
};
use nsh_core::element::LayoutDirection;
use nsh_core::prelude::*;

pub fn preview() -> impl IntoElement {
    view()
        .flex_row()
        .items_center()
        .gap_4()
        .direction(LayoutDirection::Rtl)
        .child(
            Avatar::new("@shadcn")
                .image(AvatarImage::new(asset!("avatar-shadcn.jpg")))
                .fallback(AvatarFallback::new("CN")),
        )
        .child(
            Avatar::new("@evilrabbit")
                .image(AvatarImage::new(asset!("avatar-evilrabbit.png")))
                .fallback(AvatarFallback::new("ER"))
                .badge(AvatarBadge::new("Online").color(AdaptiveColor::new(palette::GREEN.shade(600), palette::GREEN.shade(800)))),
        )
        .child(
            AvatarGroup::new()
                .direction(LayoutDirection::Rtl)
                .child(
                    Avatar::new("@shadcn")
                        .image(AvatarImage::new(asset!("avatar-shadcn.jpg")))
                        .fallback(AvatarFallback::new("CN"))
                        .grayscale(true),
                )
                .child(
                    Avatar::new("@maxleiter")
                        .image(AvatarImage::new(asset!("avatar-maxleiter.png")))
                        .fallback(AvatarFallback::new("LR"))
                        .grayscale(true),
                )
                .child(
                    Avatar::new("@evilrabbit")
                        .image(AvatarImage::new(asset!("avatar-evilrabbit.png")))
                        .fallback(AvatarFallback::new("ER"))
                        .grayscale(true),
                )
                .count(AvatarGroupCount::new(
                    "ثلاثة أشخاص آخرون",
                    text("+٣").text_sm(),
                )),
        )
}
