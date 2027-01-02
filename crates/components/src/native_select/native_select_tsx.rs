//! Native Shell TSX bindings.
use nsh_core::prelude::*;

#[derive(Debug, Clone, PartialEq, Props)]
pub struct NativeSelectProps {
    pub accessibility_label: Prop<SharedString>,
    pub items: Prop<Vec<nsh_base::SelectItem>>,
    pub placeholder: Prop<SharedString>,
    #[prop(default)]
    pub disabled: Prop<bool>,
    #[prop(default)]
    pub invalid: Prop<bool>,
}

#[derive(Debug, Clone, PartialEq, Event)]
pub enum NativeSelectEvent {
    #[args(value)]
    Change(Option<SharedString>),
}

/// Present labeled options, preserving adjacent option groups.
#[component]
pub fn NativeSelect(props: NativeSelectProps, cx: Scope<NativeSelectEvent>) -> impl IntoElement {
    use crate::native_select::{NativeSelect, NativeSelectOptGroup, NativeSelectOption};
    let mut control = NativeSelect::new(props.accessibility_label.get())
        .placeholder(props.placeholder.get())
        .disabled(props.disabled)
        .invalid(props.invalid)
        .on_change(move |value| cx.emit(NativeSelectEvent::Change(value)));
    let items = props.items.get();
    let option = |item: &nsh_base::SelectItem| {
        NativeSelectOption::new(item.value.clone(), item.title.clone()).disabled(item.disabled)
    };
    for group in items.chunk_by(|a, b| a.group == b.group) {
        if let Some(label) = &group[0].group {
            let choices = group
                .iter()
                .fold(NativeSelectOptGroup::new(label.clone()), |choices, item| {
                    choices.option(option(item))
                });
            control = control.group(choices);
        } else {
            for item in group {
                control = control.option(option(item));
            }
        }
    }
    control
}

pub fn register(registry: &mut Registry) {
    registry.register::<NativeSelect>();
}
