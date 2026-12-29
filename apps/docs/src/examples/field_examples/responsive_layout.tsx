import { View, Text, windowSize, signal } from "nsh";
import { Input } from "nsh/base";

export function Example() {
  const value = signal("");
  return (
    <View class="gap-3 w-full max-w-96">
      <View
        class={
          windowSize().width >= 640 ? "flex-row items-center gap-2" : "gap-2"
        }
      >
        <Text class="text-sm font-medium">Responsive Layout</Text>
        <Input
          accessibilityLabel="Email"
          placeholder="Email address"
          class="border border-border p-2 rounded-md grow"
          value={value()}
          onChange={({ value: text }) => value.set(text)}
        />
      </View>
    </View>
  );
}
