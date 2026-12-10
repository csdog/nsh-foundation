use components::{rsx, trace::*};
use nsh_core::prelude::*;

pub fn example() -> impl IntoElement {
    rsx! {
        <Div>
            {
                Trace::new().child(
                    TraceLine::new(TraceTitle::new("Ran pnpm test"))
                        .description(TraceDescription::new("14s")),
                )
            }
        </Div>
    }
}
