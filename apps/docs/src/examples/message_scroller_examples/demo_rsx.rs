use components::{message_scroller::*, rsx};
use nsh_core::prelude::*;

pub fn example() -> impl IntoElement {
    let handle = MessageScrollerHandle::new();
    let messages = signal(vec![
        MessageScrollerItem::new(
            "activation",
            "We're seeing activation dip after workspace creation. Can you help me find the likely step?",
        ),
        MessageScrollerItem::new(
            "activation-reply",
            "The sharpest drop is between creating the workspace and inviting the first teammate.",
        ),
    ]);
    rsx! {
        <Div>
            {
                MessageScroller::new(handle, messages)
                    .height(160.0)
                    .render(|item| {
                        text(move || item.with(|item| item.value)).into_element()
                    })
            }
        </Div>
    }
}
