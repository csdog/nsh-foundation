use components::{rsx, textarea::invalid_textarea};
use nsh_core::prelude::*;

pub fn example() -> impl IntoElement {
    let value = signal(String::new());
    let error = element_ref();
    let invalid = move || value.with(|text| text.trim().is_empty());

    rsx! {
        <View class="w-full max-w-80 gap-2">
            <Text>Message</Text>
            {
                invalid_textarea(invalid)
                    .label("Message")
                    .placeholder("Type your message here.")
                    .value(value)
                    .on_change(move |text: &str| value.set(text.to_owned()))
                    .accessibility_described_by(move || invalid().then_some(error))
            }
            {when(invalid, move || rsx! {
                <Text class="text-destructive" elementRef={&error}>Please enter a valid message.</Text>
            })}
        </View>
    }
}
