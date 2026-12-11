mod variants_rust;
pub use variants_rust::*;

use crate::demo_source::documented_example;

documented_example!(composition_rust, "composition_rust.rs");
documented_example!(composition_rsx, "composition_rsx.rs");
