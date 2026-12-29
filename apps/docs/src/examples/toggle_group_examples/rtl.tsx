import { View, Text, signal } from "nsh";
import { Toggle, ToggleGroup } from "nsh/base";

export function Example() {
  const bold = signal(false);
  const italic = signal(false);
  const underline = signal(false);
  return (
    <View style={{ direction: "rtl" }} class="gap-3 w-full max-w-96">
      <ToggleGroup class="gap-1">
        <Toggle
          pressed={bold()}
          onChange={({ pressed }) => bold.set(pressed)}
          class="rounded-md p-2"
        >
          <Text>{bold() ? "✓ " : ""}B</Text>
        </Toggle>
        <Toggle
          pressed={italic()}
          onChange={({ pressed }) => italic.set(pressed)}
          class="rounded-md p-2"
        >
          <Text>{italic() ? "✓ " : ""}I</Text>
        </Toggle>
        <Toggle
          pressed={underline()}
          onChange={({ pressed }) => underline.set(pressed)}
          class="rounded-md p-2"
        >
          <Text>{underline() ? "✓ " : ""}U</Text>
        </Toggle>
      </ToggleGroup>
    </View>
  );
}
