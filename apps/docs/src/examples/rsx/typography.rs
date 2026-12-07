use components::{rsx, typography::*};
use nsh_core::prelude::*;

pub fn example() -> impl IntoElement {
    rsx! {
        <Div>
            {heading(HeadingLevel::H1, "Release notes")}
            {paragraph("The latest features and fixes.")}
        </Div>
    }
}
