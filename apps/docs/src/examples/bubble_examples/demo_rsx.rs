use components::{bubble::*, rsx};
use nsh_core::prelude::*;

pub fn example() -> impl IntoElement {
    rsx! {
        <Div class="w-full max-w-sm gap-6">
            {Bubble::new(BubbleContent::text("Hey there! what's up?")).align(BubbleAlign::End)}
            {
                BubbleGroup::new()
                    .child(Bubble::new(BubbleContent::text("Hey! Want to see chat bubbles?")).variant(BubbleVariant::Muted))
                    .child(Bubble::new(BubbleContent::text("I can group messages, switch sides, and keep the whole thread easy to scan."))
                        .variant(BubbleVariant::Muted)
                        .reactions(BubbleReactions::new().label("Reaction: thumbs up").child(text("👍").text_sm())))
            }
            {Bubble::new(BubbleContent::text("Sure. Hit me with your best demo.")).align(BubbleAlign::End)}
        </Div>
    }
}
