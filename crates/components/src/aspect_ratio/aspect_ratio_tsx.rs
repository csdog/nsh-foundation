//! Native Shell TSX bindings.
use nsh_core::prelude::*;

#[derive(Debug, Clone, PartialEq, Props)]
pub struct AspectRatioProps {
    pub ratio: Prop<f32>,
    pub children: Prop<Children>,
}

/// A frame sized from the available width.
#[component]
pub fn AspectRatio(props: AspectRatioProps, _cx: Scope<NoEvent>) -> impl IntoElement {
    crate::aspect_ratio::AspectRatio::new(props.ratio, props.children)
}

pub fn register(registry: &mut Registry) {
    registry.register::<AspectRatio>();
}
