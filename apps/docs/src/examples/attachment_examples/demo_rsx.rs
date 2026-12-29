use components::{attachment::*, rsx, spinner::Spinner};
use nsh_core::prelude::*;
use nsh_icon::icon;
use nsh_icon_lucide::Lucide;

pub fn example() -> impl IntoElement {
    let uploading = signal(true);
    let document = signal(true);
    let dismiss = |label: &'static str, visible: Signal<bool>| {
        AttachmentActions::new().child(AttachmentAction::with_icon(
            label,
            icon(Lucide::X).size(px(14.0)),
            move || visible.set(false),
        ))
    };
    rsx! {
        <Div class="w-full max-w-md gap-2">
            {when(uploading, move || {
                Attachment::new()
                    .state(AttachmentState::Uploading)
                    .media(AttachmentMedia::icon(Spinner::new().size(16.0).decorative()))
                    .content(AttachmentContent::new(AttachmentTitle::new("sales-dashboard.pdf"))
                        .description(AttachmentDescription::new("Uploading · 64%")))
                    .actions(dismiss("Cancel upload", uploading))
            })}
            {when(document, move || {
                Attachment::new()
                    .media(AttachmentMedia::icon(icon(Lucide::FileCode)))
                    .content(AttachmentContent::new(AttachmentTitle::new("message-renderer.tsx"))
                        .description(AttachmentDescription::new("TypeScript · 12 KB")))
                    .actions(dismiss("Remove message-renderer.tsx", document))
            })}
        </Div>
    }
}
