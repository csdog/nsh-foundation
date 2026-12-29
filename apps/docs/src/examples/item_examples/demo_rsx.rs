use components::{
    button::{ButtonSize, ButtonVariant},
    item::{ItemSize, ItemVariant},
    rsx,
};
use nsh_base::link;
use nsh_core::prelude::*;
use nsh_icon_lucide::{Lucide, icon};

pub fn example() -> impl IntoElement {
    let selected = signal(false);
    rsx! {
        <Div class="w-full max-w-md gap-6">
            <Item variant={ItemVariant::Outline}>
                <ItemContent>
                    <ItemTitle>Basic Item</ItemTitle>
                    <ItemDescription>A simple item with title and description.</ItemDescription>
                </ItemContent>
                <ItemActions>
                    <Button
                        size={ButtonSize::Small}
                        variant={ButtonVariant::Outline}
                        onPress={move || selected.set(true)}
                    >
                        <Text>Action</Text>
                    </Button>
                </ItemActions>
            </Item>
            <Link
                href="https://ui.shadcn.com/docs/components/base/item"
                accessibilityLabel="Your profile has been verified."
                class="w-full"
            >
                <Item variant={ItemVariant::Outline} size={ItemSize::Small}>
                    <ItemMedia>{icon(Lucide::BadgeCheck).size(px(20.0))}</ItemMedia>
                    <ItemContent>
                        <ItemTitle>Your profile has been verified.</ItemTitle>
                    </ItemContent>
                    <ItemActions>{icon(Lucide::ChevronRight)}</ItemActions>
                </Item>
            </Link>
            {when(move || selected.get(), || text("Action selected in preview.").text_sm())}
        </Div>
    }
}
