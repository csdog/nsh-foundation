use components::alert_dialog::{
    AlertDialog, AlertDialogAction, AlertDialogCancel, AlertDialogContent, AlertDialogDescription,
    AlertDialogFooter, AlertDialogHeader, AlertDialogTitle, AlertDialogTrigger,
};
use nsh_core::prelude::*;

pub fn preview() -> impl IntoElement {
    let dialog = AlertDialog::new(signal(false));
    let confirmed = signal(false);
    let header = AlertDialogHeader::new(
        AlertDialogTitle::new("Are you absolutely sure?"),
        AlertDialogDescription::new(
            "This action cannot be undone. This will permanently delete your account from our servers.",
        ),
    );
    let footer = AlertDialogFooter::new(
        AlertDialogCancel::new("Cancel"),
        AlertDialogAction::new("Continue", move || confirmed.set(true)),
    );
    view()
        .gap_2()
        .items_center()
        .child(AlertDialogTrigger::new(dialog, "Show Dialog"))
        // Use the Geist family registered by this app, including in the modal.
        .child(AlertDialogContent::new(dialog, header, footer).font_family("Foundation Preview 11"))
        .child(when(confirmed, || {
            text("Confirmed in this preview.")
                .role(AccessibilityRole::Alert)
                .text_sm()
        }))
}
