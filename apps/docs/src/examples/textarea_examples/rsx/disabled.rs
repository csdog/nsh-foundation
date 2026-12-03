use components::rsx;
use nsh_core::prelude::*;

pub fn example() -> impl IntoElement {
    rsx! {
        <View class="w-full max-w-80 gap-2">
            <Text class="opacity-50">Message</Text>
            <Textarea
                accessibilityLabel="Message"
                placeholder="Type your message here."
                disabled={true}
                readonly={true}
            />
        </View>
    }
}
