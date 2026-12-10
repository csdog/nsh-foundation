#[path = "edge_to_edge_rust.rs"]
pub(crate) mod edge_to_edge;
#[path = "image_rust.rs"]
pub(crate) mod image;
#[path = "login_rust.rs"]
pub(crate) mod login;
#[path = "small_rust.rs"]
pub(crate) mod small;

use crate::demo_source::documented_example;

documented_example!(composition_rust, "composition_rust.rs");
documented_example!(composition_rsx, "composition_rsx.rs");
