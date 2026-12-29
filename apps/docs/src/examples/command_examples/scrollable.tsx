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
          { id: "0", label: "Calendar" },
          { id: "1", label: "Search" },
          { id: "2", label: "Settings" },
          { id: "3", label: "New item 0" },
          { id: "4", label: "New item 1" },
          { id: "5", label: "New item 2" },
          { id: "6", label: "New item 3" },
          { id: "7", label: "New item 4" },
          { id: "8", label: "New item 5" },
          { id: "9", label: "New item 6" },
          { id: "10", label: "New item 7" },
          { id: "11", label: "New item 8" },
          { id: "12", label: "New item 9" },
          { id: "13", label: "New item 10" },
          { id: "14", label: "New item 11" },
          { id: "15", label: "New item 12" },
          { id: "16", label: "New item 13" },
          { id: "17", label: "New item 14" },
        ]}
        onSelect={({ id }) => selection.set(id)}
      />
      <Text>{selection()}</Text>
    </View>
  );
}
