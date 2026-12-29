import { View, Text, signal } from "nsh";
import { ContextMenuPreview } from "nsh-foundation/native";

export function Example() {
  const status = signal("Hold or right click to preview");
  return (
    <View class="gap-3 w-full max-w-96">
      <ContextMenuPreview
        triggerLabel="Meeting notes"
        actions={["Pin note", "Archive note"]}
        previewLabel="Open note"
        onPreviewPress={() => status.set("Opened note")}
        onSelect={({ index }) =>
          status.set(index === 0 ? "Pinned note" : "Archived note")
        }
      >
        <View class="p-5 gap-2">
          <Text class="text-sm">Tuesday, 10 AM</Text>
          <Text class="text-xl">Design review</Text>
          <Text>Review prototypes and plan the next release.</Text>
        </View>
      </ContextMenuPreview>
      <Text class="text-sm">{status()}</Text>
    </View>
  );
}
