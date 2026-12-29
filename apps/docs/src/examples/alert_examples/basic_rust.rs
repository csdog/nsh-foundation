use components::alert::{Alert, AlertDescription, AlertTitle};
use nsh_core::prelude::*;
use nsh_icon::icon;
use nsh_icon_lucide::Lucide;

pub fn preview() -> impl IntoElement {
    Alert::new()
        .icon(icon(Lucide::CircleCheck))
        .title(AlertTitle::new("Account updated successfully"))
        .description(AlertDescription::new(
            "Your profile information has been saved. Changes will be reflected immediately.",
        ))
}
