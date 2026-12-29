import { View, Text, signal } from "nsh";
import { Button } from "nsh-foundation/native";
import { Link } from "nsh/base";

export function Example() {
  const done = signal(false);
  return (
    <View class="gap-3 w-full max-w-96">
      <View class="rounded-xl p-3 gap-2 bg-muted self-start">
        <Text class="font-medium">Can we meet on Tuesday?</Text>
        <Button onPress={() => done.set(true)}>
          <Text>{done() ? "Done" : "Open"}</Text>
        </Button>
        <Link href="https://nsh.dev/">
          <Text>Documentation</Text>
        </Link>
      </View>
    </View>
  );
}
