//! Native Shell TSX bindings.
use nsh_core::prelude::*;

#[derive(Debug, Clone, PartialEq, Props)]
pub struct TraceProps {
    pub children: Prop<Children>,
}

/// Stack trace lines and interactive steps.
#[component]
pub fn Trace(props: TraceProps, _cx: Scope<NoEvent>) -> impl IntoElement {
    crate::trace::Trace::new().child(props.children)
}

#[derive(Debug, Clone, PartialEq, Props)]
pub struct TraceLineProps {
    pub title: Prop<SharedString>,
    pub status: Prop<Option<SharedString>>,
    pub description: Prop<Option<SharedString>>,
    #[prop(default)]
    pub collapsible: Prop<bool>,
    #[prop(default)]
    pub default_open: Prop<bool>,
    pub children: Prop<Children>,
}

/// A status line with optional expandable details.
#[component]
pub fn TraceLine(props: TraceLineProps, _cx: Scope<NoEvent>) -> impl IntoElement {
    use crate::trace::{
        TraceCollapsible, TraceCollapsibleContent, TraceCollapsibleTrigger, TraceDescription,
        TraceLine, TraceStatus, TraceTitle,
    };
    let mut line = TraceLine::new(TraceTitle::new(move || props.title.get())).status(move || {
        match props.status.get().as_deref() {
            Some("running") => TraceStatus::Running,
            Some("pending") => TraceStatus::Pending,
            Some("error") => TraceStatus::Error,
            _ => TraceStatus::Default,
        }
    });
    if let Some(description) = props.description.get() {
        line = line.description(TraceDescription::new(description));
    }
    if props.collapsible.get() {
        TraceCollapsible::new(
            TraceCollapsibleTrigger::new(line),
            TraceCollapsibleContent::new(view().child(props.children)),
        )
        .default_open(props.default_open.get())
        .into_element()
    } else {
        line.into_element()
    }
}

pub fn register(registry: &mut Registry) {
    registry.register::<Trace>().register::<TraceLine>();
}
