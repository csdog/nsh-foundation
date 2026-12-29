import { View, Text, signal } from "nsh";
import { Button } from "nsh-foundation/native";
import { Input } from "nsh/base";

export function Example() {
  const done = signal(false);
  return (
    <View class="gap-3 w-full max-w-96">
      <View class="rounded-xl p-3 gap-2 items-center justify-center">
        <Text class="font-medium">No projects yet</Text>
        <Button onPress={() => done.set(true)}>
          <Text>{done() ? "Done" : "Create project"}</Text>
        </Button>
        <Input
          class="border border-border rounded-md px-3 py-2"
          placeholder="Email address"
          keyboardType="email-address"
        />
      </View>
    </View>
  );
}
