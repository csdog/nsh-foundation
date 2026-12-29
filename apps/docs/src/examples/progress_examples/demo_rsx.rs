use components::{progress::Progress, rsx};
use nsh_core::prelude::*;
use std::time::Duration;

pub fn example() -> impl IntoElement {
    let value = signal(13.0_f32);
    effect(move || {
        let timer = set_timeout(Duration::from_millis(500), move || value.set(66.0));
        cleanup(move || timer.cancel());
    });
    rsx! {
        <Div style={|s| s.w(percentage(0.6))}>
            {Progress::new(value).accessibility_label("Example progress")}
        </Div>
    }
}
