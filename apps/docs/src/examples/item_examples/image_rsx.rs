use components::{
    item::{ItemMediaVariant, ItemVariant},
    rsx,
};
use nsh_base::link;
use nsh_core::prelude::*;

pub fn example() -> impl IntoElement {
    let songs = [
        (
            "Midnight City Lights",
            "Neon Dreams",
            "Electric Nights",
            "3:45",
            asset!("item-midnight.png"),
        ),
        (
            "Coffee Shop Conversations",
            "The Morning Brew",
            "Urban Stories",
            "4:05",
            asset!("item-coffee.png"),
        ),
        (
            "Digital Rain",
            "Cyber Symphony",
            "Binary Beats",
            "3:30",
            asset!("item-rain.png"),
        ),
    ];
    let rows = songs.map(|(title, artist, album, duration, cover)| {
        rsx! {
            <Link
                href="https://ui.shadcn.com/docs/components/base/item"
                accessibilityLabel={title}
                class="w-full rounded-2xl hover:bg-muted focus-visible:ring-3 focus-visible:ring-ring/50"
            >
                <Item variant={ItemVariant::Outline}>
                    <ItemMedia variant={ItemMediaVariant::Image}>
                        {image(cover).size(px(40.0)).object_fit(ResizeMode::Cover)
                            .role(AccessibilityRole::Image).label(title).grayscale(1.0)}
                    </ItemMedia>
                    <ItemContent>
                        <ItemTitle>{format!("{title} - {album}")}</ItemTitle>
                        <ItemDescription>{artist}</ItemDescription>
                    </ItemContent>
                    <ItemContent>
                        <ItemDescription>{duration}</ItemDescription>
                    </ItemContent>
                </Item>
            </Link>
        }
    });
    rsx! { <ItemGroup class="w-full max-w-md">{rows}</ItemGroup> }
}
