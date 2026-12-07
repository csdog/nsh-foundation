//! Scoped tokens for rendering components inside an independently themed preview.

use std::sync::Arc;

use nsh_base::Theme;
use nsh_core::prelude::{provide_context, use_context};

#[derive(Clone)]
struct ThemeOverride {
    theme: Arc<Theme>,
    dark: bool,
}

/// Supplies a theme to component children created in the current reactive scope.
/// Set both appearance entries to the preview palette when the surrounding
/// application can use a different color scheme.
pub fn provide_theme_override(theme: Theme, dark: bool) {
    provide_context(ThemeOverride {
        theme: Arc::new(theme),
        dark,
    });
}

pub(crate) fn theme() -> Arc<Theme> {
    use_context::<ThemeOverride>().map_or_else(nsh_base::theme, |scope| scope.theme)
}

pub(crate) fn dark() -> bool {
    use_context::<ThemeOverride>().map_or_else(nsh_core::element::dark, |scope| scope.dark)
}
