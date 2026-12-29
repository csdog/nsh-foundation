import { View, Text, signal } from "nsh";
import { Toggle } from "nsh/base";

export function Example() {
  const bold = signal(false);
  return (
    <View style={{ direction: "rtl" }} class="gap-3 w-full max-w-96">
      <Toggle
        pressed={bold()}
        onChange={({ pressed }) => bold.set(pressed)}
        class="rounded-md p-2"
      >
        <Text>{bold() ? "✓ " : ""}B</Text>
      </Toggle>
    </View>
  );
}
