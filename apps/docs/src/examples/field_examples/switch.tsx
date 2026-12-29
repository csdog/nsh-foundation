import { View, Text, signal } from "nsh";
import { Switch } from "nsh-foundation/native";

export function Example() {
  const value = signal("");
  return (
    <View class="gap-3 w-full max-w-96">
      <Text class="text-sm font-medium">Switch</Text>
      <Switch
        accessibilityLabel="Notifications"
        checked={value() === "yes"}
        onChange={({ checked }) => value.set(checked ? "yes" : "")}
      />
    </View>
  );
}
