//! Reference surfaces specific to the shadcn Blocks and Charts galleries.
//! Keep ordinary component themes and the Create preview independent.

use nsh_base::theme;
use nsh_core::{element::palette, prelude::*};

pub fn ink() -> AdaptiveColor {
    AdaptiveColor::new(palette::BLACK, theme().foreground.dark)
}

pub fn action() -> AdaptiveColor {
    AdaptiveColor::new(palette::BLACK, theme().primary.dark)
}

pub fn sidebar() -> AdaptiveColor {
    AdaptiveColor::new(palette::NEUTRAL.shade(50), theme().card.dark)
}

pub fn placeholder() -> AdaptiveColor {
    // Upstream uses bg-muted/50 over the page, not an opaque selected row.
    theme().muted.opacity(0.5)
}

pub fn chart_grid() -> AdaptiveColor {
    theme().muted.opacity(0.68)
}
