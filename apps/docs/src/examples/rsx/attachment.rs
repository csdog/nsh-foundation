use components::{attachment::*, rsx};
use nsh_core::prelude::*;

pub fn example() -> impl IntoElement {
    rsx! {
        <Div>
            {
                Attachment::new().content(
                    AttachmentContent::new(AttachmentTitle::new("Report.pdf"))
                        .description(AttachmentDescription::new("PDF document")),
                )
            }
        </Div>
    }
}
