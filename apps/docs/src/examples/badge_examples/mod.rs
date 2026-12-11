#[path = "colors_rust.rs"]
pub(crate) mod colors;
#[path = "demo_rust.rs"]
pub(crate) mod demo;
#[path = "icon_rust.rs"]
pub(crate) mod icon;
#[path = "link_rust.rs"]
pub(crate) mod link;
#[path = "rtl_rust.rs"]
pub(crate) mod rtl;
#[path = "spinner_rust.rs"]
pub(crate) mod spinner;
#[path = "variants_rust.rs"]
pub(crate) mod variants;

use crate::demo_source::documented_example;

documented_example!(composition_rust, "composition_rust.rs");
documented_example!(composition_rsx, "composition_rsx.rs");
