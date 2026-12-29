import { View, Text, signal } from "nsh";
import { Switch } from "nsh-foundation/native";

export function Example() {
  const checked = signal(false);
  return (
    <View class="gap-3 w-full max-w-96">
      <View class="gap-3 rounded-xl border border-border p-4 bg-card">
        <View class="flex-row items-center gap-2">
          <Switch
            accessibilityLabel="Notifications"
            checked={checked()}
            onChange={({ checked: value }) => checked.set(value)}
          />
          <Text class="text-sm font-medium">Notifications</Text>
        </View>
      </View>
    </View>
  );
}
