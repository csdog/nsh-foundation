use components::alert::{Alert, AlertDescription, AlertTitle, AlertVariant};
use nsh_core::prelude::*;
use nsh_icon::icon;
use nsh_icon_lucide::Lucide;

pub fn preview() -> impl IntoElement {
    Alert::new()
        .variant(AlertVariant::Destructive)
        .icon(icon(Lucide::CircleAlert))
        .title(AlertTitle::new("Payment failed"))
        .description(AlertDescription::new(
            "Your payment could not be processed. Please check your payment method and try again.",
        ))
}
