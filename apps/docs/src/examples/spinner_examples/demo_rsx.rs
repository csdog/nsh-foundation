use components::{item::ItemVariant, rsx};
use nsh_core::prelude::*;

pub fn example() -> impl IntoElement {
    rsx! {
        <Div class="w-full max-w-80">
            <Item variant={ItemVariant::Muted}>
                <ItemMedia><Spinner accessibilityLabel="Loading" /></ItemMedia>
                <ItemContent><ItemTitle>Processing payment...</ItemTitle></ItemContent>
                <ItemContent><Text class="text-sm">$100.00</Text></ItemContent>
            </Item>
        </Div>
    }
}
