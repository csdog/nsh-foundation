use components::{
    button::{ButtonSize, ButtonVariant},
    item::{ItemMediaVariant, ItemVariant},
    rsx,
    ui::muted,
};
use nsh_core::prelude::*;
use nsh_icon_lucide::{Lucide, icon};

pub fn example() -> impl IntoElement {
    let reviewed = signal(false);
    rsx! {
        <Div class="w-full max-w-md gap-2">
            <Item variant={ItemVariant::Outline}>
                <ItemMedia variant={ItemMediaVariant::Icon}>{icon(Lucide::ShieldAlert)}</ItemMedia>
                <ItemContent>
                    <ItemTitle>Security Alert</ItemTitle>
                    <ItemDescription>New login detected from unknown device.</ItemDescription>
                </ItemContent>
                <ItemActions>
                    <Button
                        size={ButtonSize::Small}
                        variant={ButtonVariant::Outline}
                        onPress={move || reviewed.set(true)}
                    >
                        <Text class="text-sm font-medium">Review</Text>
                    </Button>
                </ItemActions>
            </Item>
            {when(move || reviewed.get(), || muted("Review selected in preview."))}
        </Div>
    }
}
