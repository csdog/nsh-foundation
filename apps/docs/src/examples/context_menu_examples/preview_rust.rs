use components::context_menu::{ContextMenuItem, ContextMenuPreview, context_menu};
use nsh_core::prelude::*;

pub fn example() -> impl IntoElement {
    #[cfg(target_os="ios")]
    unsafe { unsafe extern "C" {fn startPreviewTrace();} startPreviewTrace(); }
    let step=signal(0usize);
    view().child(dynamic(move || {
        let i=step.get();
        let mode=[0,0,1,2,1,0,3,4,0,1,2,4,3,2,1,0,0,1,2,3,4,4,3,2,1,0,0,1,2,3,4,4,3,2,1,0][i];
        components::context_menu::MODE.store(mode,std::sync::atomic::Ordering::Relaxed);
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
        .child(view().test_id("next-mode").on_press(move ||step.set(i+1)).child(text(move || status.get()).text_sm()))
    }))
}
