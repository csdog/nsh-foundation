import { View, Text, signal } from "nsh";
import { Button } from "nsh-foundation/native";

export function Example() {
  const selected = signal("");
  return (
    <View class="gap-3 w-full max-w-96">
      <View class="flex-row items-center gap-0">
        <Button size="small" onPress={() => selected.set("small")}>
          <Text>−</Text>
        </Button>
        <Button size="default" onPress={() => selected.set("default")}>
          <Text>default</Text>
        </Button>
        <Button size="large" onPress={() => selected.set("large")}>
          <Text>+</Text>
        </Button>
      </View>
      <Text>{selected()}</Text>
    </View>
  );
}
