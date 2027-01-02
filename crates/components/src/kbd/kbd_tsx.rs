//! Native Shell TSX bindings.
use nsh_core::prelude::*;

#[derive(Debug, Clone, PartialEq, Props)]
pub struct KbdProps {
    pub text: Prop<SharedString>,
}

/// A keyboard shortcut.
#[component]
pub fn Kbd(props: KbdProps, _cx: Scope<NoEvent>) -> impl IntoElement {
    crate::kbd::Kbd::new(props.text)
}

pub fn register(registry: &mut Registry) {
    registry.register::<Kbd>();
}
