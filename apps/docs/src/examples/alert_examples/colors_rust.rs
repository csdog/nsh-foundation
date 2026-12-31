use components::alert::{Alert, AlertColors, AlertDescription, AlertTitle};
use nsh_core::element::palette;
use nsh_core::prelude::*;
use nsh_icon::icon;
use nsh_icon_lucide::Lucide;

pub fn preview() -> impl IntoElement {
    Alert::new()
        .colors(AlertColors {
            background: AdaptiveColor::new(palette::AMBER.shade(50), palette::AMBER.shade(950)),
            border: AdaptiveColor::new(palette::AMBER.shade(200), palette::AMBER.shade(900)),
            foreground: AdaptiveColor::new(palette::AMBER.shade(900), palette::AMBER.shade(50)),
            description: AdaptiveColor::new(palette::AMBER.shade(700), palette::AMBER.shade(300)),
        })
        .icon(icon(Lucide::TriangleAlert))
        .title(AlertTitle::new("Your subscription will expire in 3 days."))
        .description(AlertDescription::new(concat!(
            "Renew now to avoid service interruption or upgrade to a paid plan ",
            "to continue using the service.",
        )))
}
