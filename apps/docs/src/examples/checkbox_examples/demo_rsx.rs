use components::{checkbox::*, rsx};
use nsh_core::prelude::*;

pub fn example() -> impl IntoElement {
    rsx! {
        <Div>
            {Checkbox::new("Send updates").default_checked(true)}
        </Div>
    }
}
