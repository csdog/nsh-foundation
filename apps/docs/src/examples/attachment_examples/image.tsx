import { View, Scroll, signal, openUrl } from "nsh";
import { Attachment } from "nsh-foundation/native";
export function Example() {
  const files = signal([
    ["workspace", "1497366754035-f200968a6e72"],
    ["desk", "1497366811353-6870744d04b2"],
    ["office", "1497366858526-0766cadbe8fa"],
  ]);
  return (
    <Scroll horizontal class="w-full">
      <View class="flex-row gap-2">
        {files().map(([name, id]) => (
          <View class="w-32">
            <Attachment
              title={name + ".png"}
              description="PNG"
              src={"asset:/@docs/attachment-" + name + ".jpg"}
              preview
              removable
              onPreview={() => {
                void openUrl(
                  "https://images.unsplash.com/photo-" + id + "?w=900",
                );
              }}
              onRemove={() =>
                files.set(files().filter(([value]) => value !== name))
              }
            />
          </View>
        ))}
      </View>
    </Scroll>
  );
}
