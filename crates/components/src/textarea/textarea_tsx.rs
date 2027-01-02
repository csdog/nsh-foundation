//! Native Shell TSX bindings for the Foundation textarea.

use nsh_core::prelude::*;

/// Registers the styled Textarea in an app native module.
pub fn register(registry: &mut Registry) {
    registry.register::<Textarea>();
}

#[derive(Debug, Clone, PartialEq, Props)]
pub struct TextareaProps {
    /// The accessible name of the input.
    pub accessibility_label: Prop<SharedString>,
    /// Help or validation text announced with the input.
    #[prop(default)]
    pub accessibility_description: Prop<SharedString>,
    /// The hint shown while the input is empty.
    #[prop(default)]
    pub placeholder: Prop<String>,
    /// The current text when controlled. Update it from onChange.
    pub value: Prop<Option<String>>,
    /// Prevents editing.
    #[prop(default)]
    pub disabled: Prop<bool>,
    /// Highlights a validation error.
    #[prop(default)]
    pub invalid: Prop<bool>,
}

#[derive(Debug, Clone, PartialEq, Event)]
pub enum TextareaEvent {
    /// The text requested by the user.
    #[args(value)]
    Change(String),
}

/// A styled multiline input.
#[component]
pub fn Textarea(props: TextareaProps, cx: Scope<TextareaEvent>) -> impl IntoElement {
    let draft = signal(String::new());
    super::invalid_textarea(props.invalid)
        .label(props.accessibility_label)
        .accessibility_description(props.accessibility_description)
        .placeholder(props.placeholder)
        .disabled(props.disabled)
        .readonly(props.disabled)
        .value(move || props.value.get().unwrap_or_else(|| draft.get()))
        .on_change(move |value: &str| {
            if props.value.get_untracked().is_none() {
                draft.set(value.to_owned());
            }
            cx.emit(TextareaEvent::Change(value.to_owned()));
        })
}
