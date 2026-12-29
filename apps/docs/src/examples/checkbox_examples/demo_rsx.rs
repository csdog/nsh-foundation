use components::{checkbox::Checkbox, rsx};
use nsh_core::prelude::*;

pub fn example() -> impl IntoElement {
    let terms = "Accept terms and conditions";
    let notifications = "Enable notifications";
    rsx! {
        <Div class="w-full max-w-sm gap-4">
            {Checkbox::new(terms)}
            {Checkbox::new(terms).description("By clicking this checkbox, you agree to the terms.").default_checked(true)}
            {Checkbox::new(notifications).disabled(true)}
            {Checkbox::new(notifications).description("You can enable or disable notifications at any time.").card()}
        </Div>
    }
}
