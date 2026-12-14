//! Pairs a documentation snippet with the file compiled for its preview.

use nsh_core::prelude::AnyElement;

#[derive(Clone, Copy)]
pub(crate) struct DemoSource {
    pub text: &'static str,
    pub render: Option<fn() -> AnyElement>,
}

impl DemoSource {
    pub const fn text(text: &'static str) -> Self {
        Self { text, render: None }
    }

    pub const fn compiled(text: &'static str, render: fn() -> AnyElement) -> Self {
        Self {
            text,
            render: Some(render),
        }
    }
}

// Stable const evaluation does not support string patterns in a match.
pub(crate) const fn same_label(a: &str, b: &str) -> bool {
    if a.len() != b.len() {
        return false;
    }
    let mut i = 0;
    while i < a.len() {
        if a.as_bytes()[i] != b.as_bytes()[i] {
            return false;
        }
        i += 1;
    }
    true
}

/// Declares a standalone example file with an `example()` entry point.
macro_rules! documented_example {
    ($name:ident, $path:literal) => {
        documented_example!($name, $path, example);
    };
    ($name:ident, $path:literal, $entry:ident) => {
        pub(crate) mod $name {
            mod source {
                include!($path);
            }

            pub(crate) use source::$entry as example;

            pub(crate) const CODE: $crate::demo_source::DemoSource =
                $crate::demo_source::DemoSource::compiled(include_str!($path), || {
                    nsh_core::prelude::IntoElement::into_element(example())
                });
        }
    };
}

pub(crate) use documented_example;
