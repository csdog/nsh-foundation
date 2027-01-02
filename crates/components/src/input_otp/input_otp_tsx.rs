//! Native Shell TSX bindings.
use nsh_core::prelude::*;

#[derive(Debug, Clone, PartialEq, Props)]
pub struct InputOtpProps {
    pub accessibility_label: Prop<SharedString>,
    pub length: Prop<u32>,
    pub value: Prop<SharedString>,
    pub group_size: Prop<Option<u32>>,
    #[prop(default)]
    pub alphanumeric: Prop<bool>,
    #[prop(default)]
    pub disabled: Prop<bool>,
    #[prop(default)]
    pub invalid: Prop<bool>,
}

#[derive(Debug, Clone, PartialEq, Event)]
pub enum InputOtpEvent {
    #[args(value)]
    Change(SharedString),
}

/// One editable code with an optional separator between groups.
#[component]
pub fn InputOtp(props: InputOtpProps, cx: Scope<InputOtpEvent>) -> impl IntoElement {
    use crate::input_otp::{InputOtp, InputOtpGroup, InputOtpPattern, InputOtpSeparator};
    let length = props.length.get().clamp(1, 64) as usize;
    let value = signal(props.value.get().to_string());
    effect(move || {
        let next = props.value.get();
        if !value.with_untracked(|s| s == next.as_str()) {
            value.set(next.to_string());
        }
    });
    let mut otp = InputOtp::new(props.accessibility_label, length)
        .value(value)
        .disabled(props.disabled)
        .invalid(props.invalid)
        .on_change(move |code| cx.emit(InputOtpEvent::Change(code.to_owned().into())));
    if props.alphanumeric.get() {
        otp = otp.pattern(InputOtpPattern::Alphanumeric);
    }
    if let Some(size) = props.group_size.get().filter(|n| *n > 0) {
        let size = size as usize;
        for start in (0..length).step_by(size) {
            if start > 0 {
                otp = otp.separator(InputOtpSeparator::new());
            }
            otp = otp.group(InputOtpGroup::slots(start..(start + size).min(length)));
        }
    }
    otp
}

pub fn register(registry: &mut Registry) {
    registry.register::<InputOtp>();
}
