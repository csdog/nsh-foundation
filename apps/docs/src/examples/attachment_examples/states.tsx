import { View, Text, signal } from "nsh";
import { Attachment, Button } from "nsh-foundation/native";
export function Example() {
  const files = signal([
    ["selected-file.pdf", "idle", "Ready to upload"],
    ["design-system.zip", "uploading", "Uploading · 64%"],
    ["market-research.pdf", "processing", "Processing document"],
    ["financial-model.xlsx", "error", "Upload failed"],
    ["uploaded-report.pdf", "done", "Complete"],
  ]);
  return (
    <View class="gap-2 w-full max-w-96">
      {files().map(([title, state, description]) => (
        <View>
          <Attachment
            title={title}
            description={description}
            state={state}
            removable
            onRemove={() =>
              files.set(files().filter(([name]) => name !== title))
            }
          />
          {state === "error" ? (
            <Button
              onPress={() =>
                files.set(
                  files().map((entry) =>
                    entry[0] === title ? [title, "done", "Complete"] : entry,
                  ),
                )
              }
            >
              <Text>Retry</Text>
            </Button>
          ) : null}
        </View>
      ))}
    </View>
  );
}
