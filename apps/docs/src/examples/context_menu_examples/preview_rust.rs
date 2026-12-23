use components::context_menu::{ContextMenuItem, ContextMenuPreview, context_menu};
use nsh_core::prelude::*;

pub fn example() -> impl IntoElement {
    #[cfg(target_os="ios")]
    unsafe { unsafe extern "C" {fn startPreviewTrace();} startPreviewTrace(); }
    let status = signal("Hold or right click to preview");
    view()
        .gap_2()
        .child(
            context_menu()
                .trigger(
                    view()
                        .test_id("note-trigger")
                        .app_class("rounded-xl border border-border px-5 py-3")
                        .child(text("Meeting notes")),
                )
                .preview(
                    ContextMenuPreview::new()
                        .test_id("note-preview")
                        .accessibility_label("Open note")
                        .on_press(move || status.set("Opened note"))
                        .child(move || {
                            view()
                                .app_class("p-5 gap-2")
                                .child(text("Tuesday, 10 AM").text_sm())
                                .child(text("Design review").text_xl())
                                .child(text("Review prototypes and plan the next release."))
                        }),
                )
                .item(ContextMenuItem::new("Pin note").on_select(move || status.set("Pinned note")))
                .item(
                    ContextMenuItem::new("Archive note")
                        .on_select(move || status.set("Archived note")),
                ),
        )
        .child(text(move || status.get()).text_sm())
}
