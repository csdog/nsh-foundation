use components::{
    field::{Field, FieldDescription, FieldLabel},
    rsx,
};
use nsh_core::prelude::*;

pub fn example() -> impl IntoElement {
    let target = element_ref();
    let detail = element_ref();
    rsx! {
        <Div class="w-full max-w-80">
            {
                Field::new()
                    .child(FieldLabel::new("API Key").for_control(target))
                    .child(rsx! {
                        <Input accessibilityLabel="API Key" placeholder="sk-..." masked={true}
                            autoCorrect={false} autoCapitalize={AutoCapitalize::None}
                            elementRef={&target} accessibilityDescribedBy={Some(detail)} />
                    })
                    .child(FieldDescription::new("Use a sample key to try the masked input.").element_ref(&detail))
            }
        </Div>
    }
}
