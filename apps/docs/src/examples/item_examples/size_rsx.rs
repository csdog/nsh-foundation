use components::{
    item::{ItemMediaVariant, ItemSize, ItemVariant},
    rsx,
};
use nsh_core::prelude::IntoElement;
use nsh_icon_lucide::{Lucide, icon};

pub fn example() -> impl IntoElement {
    rsx! {
        <Div class="w-full max-w-md gap-6">
            <Item variant={ItemVariant::Outline}>
                <ItemMedia variant={ItemMediaVariant::Icon}>{icon(Lucide::Inbox)}</ItemMedia>
                <ItemContent>
                    <ItemTitle>Default Size</ItemTitle>
                    <ItemDescription>The standard size for most use cases.</ItemDescription>
                </ItemContent>
            </Item>
            <Item variant={ItemVariant::Outline} size={ItemSize::Small}>
                <ItemMedia variant={ItemMediaVariant::Icon}>{icon(Lucide::Inbox)}</ItemMedia>
                <ItemContent>
                    <ItemTitle>Small Size</ItemTitle>
                    <ItemDescription>A compact size for dense layouts.</ItemDescription>
                </ItemContent>
            </Item>
            <Item variant={ItemVariant::Outline} size={ItemSize::ExtraSmall}>
                <ItemMedia variant={ItemMediaVariant::Icon}>{icon(Lucide::Inbox)}</ItemMedia>
                <ItemContent>
                    <ItemTitle>Extra Small Size</ItemTitle>
                    <ItemDescription>The most compact size available.</ItemDescription>
                </ItemContent>
            </Item>
        </Div>
    }
}
