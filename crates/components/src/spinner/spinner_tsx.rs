//! Native Shell TSX bindings.
use nsh_core::prelude::*;

#[derive(Debug, Clone, PartialEq, Props)]
pub struct SpinnerProps {
    pub size: Prop<Option<f32>>,
}

/// Indeterminate loading indicator.
#[component]
pub fn Spinner(props: SpinnerProps, _cx: Scope<NoEvent>) -> impl IntoElement {
    crate::spinner::Spinner::new().size(props.size.get().unwrap_or(16.))
}

pub fn register(registry: &mut Registry) {
    registry.register::<Spinner>();
}
