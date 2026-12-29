use components::{
    item::{ItemMediaVariant, ItemVariant},
    rsx,
};
use nsh_core::prelude::IntoElement;
use nsh_icon_lucide::{Lucide, icon};

pub fn example() -> impl IntoElement {
    rsx! {
        <ItemGroup class="w-full max-w-md gap-6">
            <Item>
                <ItemMedia variant={ItemMediaVariant::Icon}>{icon(Lucide::Inbox)}</ItemMedia>
                <ItemContent>
                    <ItemTitle>Default Variant</ItemTitle>
                    <ItemDescription>Transparent background with no border.</ItemDescription>
                </ItemContent>
            </Item>
            <Item variant={ItemVariant::Outline}>
                <ItemMedia variant={ItemMediaVariant::Icon}>{icon(Lucide::Inbox)}</ItemMedia>
                <ItemContent>
                    <ItemTitle>Outline Variant</ItemTitle>
                    <ItemDescription>Outlined style with a visible border.</ItemDescription>
                </ItemContent>
            </Item>
            <Item variant={ItemVariant::Muted}>
                <ItemMedia variant={ItemMediaVariant::Icon}>{icon(Lucide::Inbox)}</ItemMedia>
                <ItemContent>
                    <ItemTitle>Muted Variant</ItemTitle>
                    <ItemDescription>Muted background for secondary content.</ItemDescription>
                </ItemContent>
            </Item>
        </ItemGroup>
    }
}
