//! Native Shell TSX bindings.
use crate::separator;
use nsh_core::prelude::*;

#[derive(Debug, Clone, PartialEq, Props)]
pub struct SeparatorProps {
    #[prop(default)]
    pub vertical: Prop<bool>,
}

/// A horizontal or vertical divider.
#[component]
pub fn Separator(props: SeparatorProps, _cx: Scope<NoEvent>) -> impl IntoElement {
    let mut separator = separator::Separator::new();
    if props.vertical.get() {
        separator = separator.orientation(separator::SeparatorOrientation::Vertical);
    }
    separator
}

pub fn register(registry: &mut Registry) {
    registry.register::<Separator>();
}
