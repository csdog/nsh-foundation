use components::{button::Button, rsx};
use nsh_core::prelude::*;

pub fn example() -> impl IntoElement {
    let draft = signal(String::new());
    let status = signal("");

    rsx! {
        <View class="w-full max-w-80 gap-2">
            <Textarea
                accessibilityLabel="Message"
                placeholder="Type your message here."
                value={draft}
                onChange={move |text: &str| {
                    draft.set(text.to_owned());
                    status.set("");
                }}
            />
            {Button::new("Send message").on_press(move || {
                if draft.with_untracked(|text| text.trim().is_empty()) {
                    status.set("Enter a message first.");
                } else {
                    draft.set(String::new());
                    status.set("Message sent in this preview.");
                }
            })}
            {text(move || SharedString::from(status.get())).app_class("text-muted-foreground")}
        </View>
    }
}
