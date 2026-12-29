import { View, Scroll, signal } from "nsh";
import { Attachment } from "nsh-foundation/native";
export function Example() {
  const files = signal([
    ["briefing-notes.pdf", "PDF · 1.4 MB"],
    ["workspace.png", "PNG · 820 KB"],
    ["customers.csv", "CSV · 18 KB"],
    ["renderer.tsx", "TSX · 12 KB"],
  ]);
  return (
    <Scroll horizontal class="w-full">
      <View class="flex-row gap-2">
        {files().map(([title, detail]) => (
          <View class="w-64">
            <Attachment
              title={title}
              description={detail}
              removable
              onRemove={() =>
                files.set(files().filter(([name]) => name !== title))
              }
            />
          </View>
        ))}
      </View>
    </Scroll>
  );
}
