import { View } from "nsh";
import { Attachment } from "nsh-foundation/native";
export function Example() {
  return (
    <View class="gap-2 w-full max-w-96">
      {["default", "sm", "xs"].map((size) => (
        <Attachment size={size} title="report.pdf" description="PDF · 2.4 MB" />
      ))}
    </View>
  );
}
