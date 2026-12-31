import { View, Text, signal } from "nsh";
import { Switch } from "nsh-foundation/native";

export function Example() {
  const checked = signal(false);
  return (
    <View class="gap-3 w-full max-w-96">
      <View class="flex-row items-center gap-2">
        <Switch
          accessibilityLabel="Airplane Mode"
          checked={checked()}
          onChange={({ checked: value }) => checked.set(value)}
        />
        <Text class="text-sm font-medium">Airplane Mode</Text>
      </View>
    </View>
  );
}
