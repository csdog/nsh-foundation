use components::{
    button::{ButtonSize, ButtonVariant},
    collapsible::*,
    rsx,
};
use nsh_core::prelude::*;
use nsh_icon::icon;
use nsh_icon_lucide::Lucide;

pub fn example() -> impl IntoElement {
    let trigger = CollapsibleTrigger::render(|_| {
        rsx! {
            <Button
                accessibilityLabel="Toggle details"
                variant={ButtonVariant::Ghost}
                size={ButtonSize::Icon}
                iconStart={icon(Lucide::ChevronsUpDown)}
            />
        }
        .surface()
    });
    let details = rsx! {
        <Div class="gap-2 pt-2">
            <Text>"Shipping address: 100 Market St, San Francisco"</Text>
            <Text>"Items: 2x Studio Headphones"</Text>
        </Div>
    };
    Collapsible::new(trigger, CollapsibleContent::new(details)).header(|button| {
        rsx! {
            <Div class="gap-2">
                <Div class="flex-row items-center justify-between">
                    <Text>"Order #4189"</Text>
                    {button}
                </Div>
                <Text>"Status: Shipped"</Text>
            </Div>
        }
    })
}
