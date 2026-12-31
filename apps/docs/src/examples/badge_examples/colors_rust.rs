use components::badge::Badge;
use nsh_core::element::palette;
use nsh_core::prelude::*;

pub fn preview() -> impl IntoElement {
    let mut row = view().flex_row().flex_wrap().gap_2();
    for (label, background, foreground) in [
        (
            "Blue",
            AdaptiveColor::new(palette::BLUE.shade(50), palette::BLUE.shade(950)),
            AdaptiveColor::new(palette::BLUE.shade(700), palette::BLUE.shade(300)),
        ),
        (
            "Green",
            AdaptiveColor::new(palette::GREEN.shade(50), palette::GREEN.shade(950)),
            AdaptiveColor::new(palette::GREEN.shade(700), palette::GREEN.shade(300)),
        ),
        (
            "Sky",
            AdaptiveColor::new(palette::SKY.shade(50), palette::SKY.shade(950)),
            AdaptiveColor::new(palette::SKY.shade(700), palette::SKY.shade(300)),
        ),
        (
            "Purple",
            AdaptiveColor::new(palette::PURPLE.shade(50), palette::PURPLE.shade(950)),
            AdaptiveColor::new(palette::PURPLE.shade(700), palette::PURPLE.shade(300)),
        ),
        (
            "Red",
            AdaptiveColor::new(palette::RED.shade(50), palette::RED.shade(950)),
            AdaptiveColor::new(palette::RED.shade(700), palette::RED.shade(300)),
        ),
    ] {
        row = row.child(Badge::new(label).colors(background, foreground));
    }
    row
}
