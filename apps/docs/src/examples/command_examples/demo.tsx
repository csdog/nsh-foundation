import { View, Text, signal } from "nsh";
import { Command } from "nsh/base";

export function Example() {
  const selection = signal("");
  return (
    <View class="gap-3 w-full max-w-96">
      <Command
        class="h-56"
        placeholder="Find an action or setting"
        items={[
          { id: "calendar", label: "Calendar" },
          { id: "1", label: "Search" },
          { id: "2", label: "Settings" },
        ]}
        onSelect={({ id }) => selection.set(id)}
      />
      <Text>{selection()}</Text>
    </View>
  );
}
