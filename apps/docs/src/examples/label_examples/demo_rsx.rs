use components::{
    checkbox::{Checkbox, CheckboxState},
    label::Label,
    rsx,
};
use nsh_core::prelude::*;

pub fn example() -> impl IntoElement {
    let label = "Accept terms and conditions";
    let target = element_ref();
    let accepted = signal(false);
    rsx! {
        <Div class="flex-row items-center gap-2">
            {
                Checkbox::new(label).icon_only()
                    .checked(move || if accepted.get() { CheckboxState::True } else { CheckboxState::False })
                    .on_change(move |value| accepted.set(value))
                    .surface().element_ref(&target)
            }
            {Label::new(label).for_control(target).on_activate(move || accepted.update(|v| *v = !*v))}
        </Div>
    }
}
