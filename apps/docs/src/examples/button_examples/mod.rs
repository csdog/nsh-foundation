#[path = "default_rust.rs"]
pub(crate) mod default;
#[path = "demo_rust.rs"]
pub(crate) mod demo;
#[path = "destructive_rust.rs"]
pub(crate) mod destructive;
#[path = "ghost_rust.rs"]
pub(crate) mod ghost;
#[path = "group_demo_rust.rs"]
pub(crate) mod group_demo;
#[path = "icon_rust.rs"]
pub(crate) mod icon;
#[path = "link_rust.rs"]
pub(crate) mod link;
#[path = "outline_rust.rs"]
pub(crate) mod outline;
#[path = "render_rust.rs"]
pub(crate) mod render;
#[path = "rounded_rust.rs"]
pub(crate) mod rounded;
#[path = "rtl_rust.rs"]
pub(crate) mod rtl;
#[path = "secondary_rust.rs"]
pub(crate) mod secondary;
#[path = "size_rust.rs"]
pub(crate) mod size;
#[path = "spinner_rust.rs"]
pub(crate) mod spinner;
#[path = "with_icon_rust.rs"]
pub(crate) mod with_icon;

use crate::demo_source::documented_example;

documented_example!(composition_rust, "composition_rust.rs");
documented_example!(composition_rsx, "composition_rsx.rs");
