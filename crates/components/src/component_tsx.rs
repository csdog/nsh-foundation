//! Compatibility exports for applications using components::tsx.
use nsh_core::prelude::Registry;

macro_rules! bindings {
    ($($module:ident),* $(,)?) => {
        $(pub use crate::$module::tsx::*;)*

        /// Add the display components to an application's native module.
        pub fn register(registry: &mut Registry) {
            $(crate::$module::tsx::register(registry);)*
        }
    };
}

bindings! {
    calendar,
    questionnaire,
    message_scroller,
    sidebar,
    attachment,
    trace,
    native_select,
    slider,
    input_otp,
    spinner,
    kbd,
    aspect_ratio,
    separator,
    card,
    item,
    alert,
    code_block,
}
