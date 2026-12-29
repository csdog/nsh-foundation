use components::{input_otp::InputOtp, rsx};
use nsh_core::prelude::*;

pub fn example() -> impl IntoElement {
    rsx! {
        <Div class="w-full items-center">
            {InputOtp::new("One-time password", 6).default_value("123456")}
        </Div>
    }
}
