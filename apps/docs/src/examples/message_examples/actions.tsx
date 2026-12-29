import { View, Text, signal } from "nsh";
import { Button } from "nsh-foundation/native";

export function Example() {
  const done = signal(false);
  return (
    <View class="gap-3 w-full max-w-96">
      <View class="rounded-xl p-3 gap-2 ">
        <Text class="font-medium">Sofia</Text>
        <Text>The release is ready for review.</Text>
        <Button onPress={() => done.set(true)}>
          <Text>{done() ? "Done" : "Open"}</Text>
        </Button>
      </View>
    </View>
  );
}
