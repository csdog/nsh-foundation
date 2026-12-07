use components::{kbd::*, rsx};
use nsh_core::prelude::*;

pub fn example() -> impl IntoElement {
    rsx! {
        <Div>
            {Kbd::new("Ctrl").named("Control")}
        </Div>
    }
}
