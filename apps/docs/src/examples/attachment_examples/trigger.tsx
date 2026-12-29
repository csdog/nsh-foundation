import { Clipboard, Text, View, signal, UrlScheme } from "nsh";
import { Dialog } from "nsh/base";
import { Attachment, Button } from "nsh-foundation/native";

export function Example() {
  const visible = signal(true);
  const open = signal(false);
  const feedback = signal("");
  const title = "research-summary.pdf";
  async function copyLink() {
    const url = UrlScheme.url();
    if (!url) {
      feedback.set("No preview link available.");
      return;
    }
    try {
      const link = url.replace(
        /\/examples\/index\.html.*$/,
        "/docs/components/attachment",
      );
      const result = await Clipboard.writeText(link);
      feedback.set(
        result === "failed"
          ? "Could not copy link."
          : result === "written"
            ? "Preview link copied."
            : "Copy requested.",
      );
    } catch {
      feedback.set("Could not copy link.");
    }
  }
  return (
    <View class="w-full max-w-96 gap-2">
      {visible() ? (
        <Attachment
          title={title}
          description="Open preview dialog"
          preview
          copy
          removable
          onPreview={() => open.set(true)}
          onCopy={() => {
            void copyLink();
          }}
          onRemove={() => {
            visible.set(false);
            feedback.set("Removed " + title);
          }}
        />
      ) : null}
      <Text>{feedback()}</Text>
      <Dialog open={open()} onCancel={() => open.set(false)}>
        <View class="bg-popover p-5 gap-4 rounded-xl">
          <Text class="font-semibold">{title}</Text>
          <Text>
            The attachment opens this preview. Copy and remove operate
            independently.
          </Text>
          <Button onPress={() => open.set(false)}>
            <Text>Close</Text>
          </Button>
        </View>
      </Dialog>
    </View>
  );
}
