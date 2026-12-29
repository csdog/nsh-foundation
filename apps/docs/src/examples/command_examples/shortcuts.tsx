import { View, Text, signal } from "nsh";
import { Command } from "nsh/base";

export function Example() {
  const selection = signal("");
  return (
    <View class="gap-3 w-full max-w-96">
      <Command
        class="h-56"
        placeholder="Type a command"
        items={[
          { id: "0", label: "Calendar ⌘0" },
          { id: "1", label: "Search ⌘1" },
          { id: "2", label: "Settings ⌘2" },
        ]}
        onSelect={({ id }) => selection.set(id)}
      />
      <Text>{selection()}</Text>
    </View>
  );
}
