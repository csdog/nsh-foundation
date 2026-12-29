use components::alert::{Alert, AlertDescription, AlertTitle};
use nsh_core::prelude::*;
use nsh_icon::icon;
use nsh_icon_lucide::Lucide;

pub fn preview() -> impl IntoElement {
    view()
        .w_full()
        .gap_4()
        .child(
            Alert::new()
                .icon(icon(Lucide::CircleCheck))
                .title(AlertTitle::new("Payment successful"))
                .description(AlertDescription::new(
                    "Your payment of $29.99 has been processed. A receipt has been sent to your email address.",
                )),
        )
        .child(
            Alert::new()
                .icon(icon(Lucide::Info))
                .title(AlertTitle::new("New feature available"))
                .description(AlertDescription::new(
                    "We've added dark mode support. You can enable it in your account settings.",
                )),
        )
}
