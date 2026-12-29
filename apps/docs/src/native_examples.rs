//! Reusable Rust and Native Shell exports for the gallery's runnable examples.

use nsh_core::prelude::*;

use crate::demo_source::{DemoSource, documented_example};
use crate::examples::*;
use crate::tsx_examples::TsxExample;

pub(crate) struct ExampleSource {
    pub rust: DemoSource,
    pub rsx: DemoSource,
    pub tsx: TsxExample,
}

macro_rules! gallery_examples {
    ($($page:ident $component:ident $factory:ident $label:literal => $render:path, $rust:literal, $rsx:literal;)*) => {
        $(
            documented_example!($factory, $rsx);

            #[doc = concat!("Builds the gallery's ", stringify!($page), " example.")]
            #[doc = concat!("\n```no_run\n", include_str!($rsx), "```")]
            pub fn $factory() -> impl IntoElement {
                $render()
            }
        )*

        pub(crate) mod bindings {
            use super::*;

            $(
                #[doc = concat!("Renders the gallery's ", stringify!($page), " example.")]
                #[component]
                pub fn $component() -> impl IntoElement {
                    super::$factory()
                }
            )*
        }

        // Expose identifiers to the outer macro. A helper called from
        // inside native_module would link every TSX example into the shell.
        macro_rules! with_gallery_bindings {
            ($screens:tt) => {
                register_gallery! { $($component,)* @ $screens }
            };
        }
        pub(crate) use with_gallery_bindings;

        pub(crate) const fn source(label: &str) -> Option<ExampleSource> {
            match label {
                $(
                    name if crate::demo_source::same_label(name, $label) => Some(ExampleSource {
                        rust: DemoSource::compiled(
                            include_str!(concat!(env!("OUT_DIR"), "/snippets/", stringify!($component), "_rust.rs")),
                            || $factory().into_element(),
                        ),
                        rsx: $factory::CODE,
                        tsx: crate::tsx_examples::$component::EXAMPLE,
                    }),
                )*
                _ => None,
            }
        }

    };
}

include!("gallery_examples.in");
