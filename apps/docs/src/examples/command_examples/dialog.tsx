import { View, Text, signal } from "nsh";
import { Button } from "nsh-foundation/native";
import { Command, Dialog } from "nsh/base";

export function Example() {
  const selection = signal("");
  const open = signal(false);
  return (
    <View class="gap-3 w-full max-w-96">
      <Button onPress={() => open.set(true)}>
        <Text>Open command</Text>
      </Button>
      <Dialog open={open()} onCancel={() => open.set(false)}>
        <View class="gap-3 rounded-xl border border-border p-4 bg-card">
          <Command
            class="h-56"
            placeholder="Type a command"
            items={[
              { id: "0", label: "Calendar" },
              { id: "1", label: "Search" },
              { id: "2", label: "Settings" },
            ]}
            onSelect={({ id }) => selection.set(id)}
          />
        </View>
      </Dialog>
      <Text>{selection()}</Text>
    </View>
  );
}
