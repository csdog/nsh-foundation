import { View, Text, signal } from "nsh";
import { Button } from "nsh-foundation/native";

export function Example() {
  const selected = signal("");
  return (
    <View class="gap-3 w-full max-w-96">
      <View class="flex-row items-center gap-1">
        <View class="flex-row items-center gap-2">
          <Button variant="outline" onPress={() => selected.set("Previous")}>
            <Text>Previous</Text>
          </Button>
          <Button variant="outline" onPress={() => selected.set("Next")}>
            <Text>Next</Text>
          </Button>
        </View>
        <View class="flex-row items-center gap-2">
          <Button onPress={() => selected.set("Copy")}>
            <Text>Copy</Text>
          </Button>
          <Button onPress={() => selected.set("Paste")}>
            <Text>Paste</Text>
          </Button>
        </View>
      </View>
      <Text>{selected()}</Text>
    </View>
  );
}
