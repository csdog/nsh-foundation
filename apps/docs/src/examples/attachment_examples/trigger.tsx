import { View, Text, signal } from "nsh";
import { Button } from "nsh-foundation/native";

export function Example() {
  const done = signal(false);
  return (
    <View class="gap-3 w-full max-w-96">
      <View class="rounded-xl p-3 gap-2 border border-border">
        <View class="flex-row items-center gap-2">
          <Text>PDF</Text>
          <Text class="font-medium">brief.pdf</Text>
        </View>
        <Button onPress={() => done.set(true)}>
          <Text>{done() ? "Done" : "Open"}</Text>
        </Button>
      </View>
    </View>
  );
}
