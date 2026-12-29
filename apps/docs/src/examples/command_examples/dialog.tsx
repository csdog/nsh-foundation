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
      <Dialog open={open()} onOpenChange={({ open: next }) => open.set(next)}>
        <View class="gap-3 rounded-xl border border-border p-4 bg-card">
          <Command
            class="h-56"
            placeholder="Type a command"
            items={[
              { id: "Calendar", label: "Calendar" },
              { id: "Search", label: "Search" },
              { id: "Settings", label: "Settings" },
            ]}
            onSelect={({ id }) => {
              selection.set(id);
              open.set(false);
            }}
          />
        </View>
      </Dialog>
      <Text>{selection()}</Text>
    </View>
  );
}
