//! Native Shell TSX bindings.
use crate::alert;
use nsh_core::element::Slot;
use nsh_core::prelude::*;

#[derive(Debug, Clone, PartialEq, Props)]
pub struct AlertProps {
    pub title: Prop<SharedString>,
    #[prop(default)]
    pub destructive: Prop<bool>,
    pub action: Prop<Option<Slot>>,
    pub children: Prop<Children>,
}

/// A status message with an optional action.
#[component]
pub fn Alert(props: AlertProps, _cx: Scope<NoEvent>) -> impl IntoElement {
    let mut alert = alert::Alert::new()
        .title(alert::AlertTitle::new(props.title))
        .description(alert::AlertDescription::render(props.children));
    if props.destructive.get() {
        alert = alert.variant(alert::AlertVariant::Destructive);
    }
    if props.action.get().is_some() {
        alert = alert.action(alert::AlertAction::new(props.action.place(|slot| slot)));
    }
    alert
}

pub fn register(registry: &mut Registry) {
    registry.register::<Alert>();
}
