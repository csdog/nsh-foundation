use components::{rsx, typography::*};
use nsh_core::prelude::*;

pub fn example() -> impl IntoElement {
    rsx! {
        <Div>
            {heading(HeadingLevel::H1, "Taxing Laughter: The Joke Tax Chronicles")}
            {paragraph("Once upon a time, in a far-off land, there was a very lazy king who spent all day lounging on his throne. One day, his advisors came to him with a problem: the kingdom was running out of money.")}
            {heading(HeadingLevel::H2, "The King's Plan")}
        </Div>
    }
}
