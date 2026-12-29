import { View } from "nsh";
import { CodeBlock } from "nsh-foundation/native";

export function Example() {
  const source =
    "// This longer comment wraps onto a second line when the available width is smaller than the text.";
  return (
    <View class="gap-3 w-full max-w-96">
      <CodeBlock source={source} wrap />
    </View>
  );
}
