use components::{rsx, scroll_area::*};
use nsh_core::prelude::*;

pub fn example() -> impl IntoElement {
    rsx! {
        <Div>
            {ScrollArea::new("Release tags", rsx! {
                <Div><Text>v1.0</Text><Text>v1.1</Text><Text>v1.2</Text></Div>
            }).height(100.0).scroll_bar(ScrollBar::new(ScrollAreaOrientation::Vertical))}
        </Div>
    }
}
