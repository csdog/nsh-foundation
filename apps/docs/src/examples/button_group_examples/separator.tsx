import { View, Text, signal } from "nsh";
import { Button } from "nsh-foundation/native";

export function Example() {
  const selected = signal("");
  return (
    <View class="gap-3 w-full max-w-96">
      <View class="flex-row items-center gap-1">
        <Button onPress={() => selected.set("Save")}>
          <Text>Save</Text>
        </Button>
        <View class="h-6 w-px bg-border" />
        <Button onPress={() => selected.set("Cancel")}>
          <Text>Cancel</Text>
        </Button>
      </View>
      <Text>{selected()}</Text>
    </View>
  );
}
