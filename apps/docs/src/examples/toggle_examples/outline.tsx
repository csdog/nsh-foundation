import { View, Text, signal } from "nsh";
import { Toggle } from "nsh/base";

export function Example() {
  const bold = signal(false);
  return (
    <View class="gap-3 w-full max-w-96">
      <Toggle
        pressed={bold()}
        onChange={({ pressed }) => bold.set(pressed)}
        class="rounded-md border border-border p-2"
      >
        <Text>{bold() ? "✓ " : ""}B</Text>
      </Toggle>
    </View>
  );
}
