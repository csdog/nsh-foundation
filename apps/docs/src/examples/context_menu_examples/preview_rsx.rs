use components::rsx;
use nsh_core::prelude::*;

pub fn example() -> impl IntoElement {
    let status = signal("Hold or right click to preview");
    rsx! {
        <Div class="gap-2">
            <ContextMenu>
                <ContextMenuTrigger testID="note-trigger" class="rounded-xl border border-border px-5 py-3">
                    <Text>Meeting notes</Text>
                </ContextMenuTrigger>
                <ContextMenuPreview testID="note-preview" accessibilityLabel="Open note" onPress={move || status.set("Opened note")}>
                    <Div class="p-5 gap-2">
                        <Text class="text-sm">Tuesday, 10 AM</Text>
                        <Text class="text-xl">Design review</Text>
                        <Text>Review prototypes and plan the next release.</Text>
                    </Div>
                </ContextMenuPreview>
                <ContextMenuItem onSelect={move || status.set("Pinned note")}>Pin note</ContextMenuItem>
                <ContextMenuItem onSelect={move || status.set("Archived note")}>Archive note</ContextMenuItem>
            </ContextMenu>
            <Text class="text-sm">{text(move || status.get())}</Text>
        </Div>
    }
}
