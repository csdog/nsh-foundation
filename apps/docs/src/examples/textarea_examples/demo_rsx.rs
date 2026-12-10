use components::rsx;
use nsh_core::prelude::IntoElement;

pub fn example() -> impl IntoElement {
    rsx! {
        <Div>
            <Textarea label="Message" placeholder="Type your message here." />
        </Div>
    }
}
