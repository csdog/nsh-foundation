import { View, Text, signal } from "nsh";
import { Sidebar } from "nsh-foundation/native";
export function Example() {
  const items = ["Inbox", "Projects", "Team", "Settings"];
  const current = signal(0);
  return (
    <View class="w-full gap-2">
      <Sidebar items={items} onSelect={({ index }) => current.set(index)}>
        <View class="p-4">
          <Text class="font-semibold">{items[current()]}</Text>
        </View>
      </Sidebar>
    </View>
  );
}
