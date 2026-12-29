import { View, Text, signal } from "nsh";
import { Button } from "nsh-foundation/native";

export function Example() {
  const selected = signal("");
  return (
    <View class="gap-3 w-full max-w-96">
      <Button variant="destructive" onPress={() => selected.set("Save")}>
        <Text>Save</Text>
      </Button>
      <Text>{selected()}</Text>
    </View>
  );
}
