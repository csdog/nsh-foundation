use components::{bubble::*, rsx};
use nsh_core::prelude::*;

pub fn example() -> impl IntoElement {
    rsx! {
        <Div>
            {
                BubbleGroup::new()
                    .child(Bubble::new(BubbleContent::text("Your order has shipped.")))
            }
        </Div>
    }
}
