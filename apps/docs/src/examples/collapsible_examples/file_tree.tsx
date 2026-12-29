import { View, Text, signal } from "nsh";
import { Button } from "nsh-foundation/native";
import { Collapsible } from "nsh/base";

export function Example() {
  const open = signal(false);
  return (
    <View class="gap-3 w-full max-w-96">
      <Button variant="ghost" onPress={() => open.set(!open())}>
        <Text>{open() ? "⌄" : "›"} src</Text>
      </Button>
      <Collapsible open={open()}>
        <View class="gap-2 p-2">
          <Text>lib.rs</Text>
          <Text>main.rs</Text>
        </View>
      </Collapsible>
    </View>
  );
}
