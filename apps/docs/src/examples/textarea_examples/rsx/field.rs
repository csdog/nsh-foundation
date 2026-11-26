use components::rsx;
use nsh_core::prelude::*;

pub fn example() -> impl IntoElement {
    let help = element_ref();
    rsx! {
        <View class="w-full max-w-80 gap-2">
            <Text>Message</Text>
            <Text class="text-muted-foreground" elementRef={&help}>Enter your message below.</Text>
            <Textarea accessibilityLabel="Message" placeholder="Type your message here." accessibilityDescribedBy={Some(help)} />
        </View>
    }
}
