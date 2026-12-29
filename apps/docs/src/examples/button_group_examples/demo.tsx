import { View, Text, signal } from "nsh";
import { Button } from "nsh-foundation/native";

export function Example() {
  const selected = signal("");
  return (
    <View class="gap-3 w-full max-w-96">
      <View class="flex-row items-center gap-1">
        <Button variant="outline" onPress={() => selected.set("Archive")}>
          <Text>Archive</Text>
        </Button>
        <Button variant="outline" onPress={() => selected.set("Delete")}>
          <Text>Delete</Text>
        </Button>
      </View>
      <Text>{selected()}</Text>
    </View>
  );
}
