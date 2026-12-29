import { View, Text, signal } from "nsh";
import { Radio } from "nsh/base";

export function Example() {
  const value = signal("");
  return (
    <View class="gap-3 w-full max-w-96">
      <Text class="text-sm font-medium">Radio</Text>
      <Radio
        class="group flex-row items-center gap-2 disabled:opacity-50"
        checked={value() === "yes"}
        onChange={() => value.set("yes")}
      >
        <View class="size-4 rounded-full border border-input items-center justify-center">
          <View class="size-2 rounded-full group-checked:bg-primary" />
        </View>
        <Text>Personal</Text>
      </Radio>
    </View>
  );
}
