import { View, Text, signal, windowSize } from "nsh";
import { Sidebar, Button } from "nsh-foundation/native";
export function Example() {
  const items = ["Inbox", "Projects", "Team", "Settings"];
  const current = signal(0);
  const open = signal(windowSize().width >= 768);
  return (
    <View class="w-full gap-2">
      <Button onPress={() => open.set(!open())}>
        <Text>{open() ? "Close Sidebar" : "Open Sidebar"}</Text>
      </Button>
      <Sidebar
        items={items}
        open={open()}
        onOpenChange={({ open: value }) => open.set(value)}
        onSelect={({ index }) => current.set(index)}
      >
        <View class="p-4">
          <Text class="font-semibold">{items[current()]}</Text>
        </View>
      </Sidebar>
    </View>
  );
}
