import { View, Text, signal } from "nsh";
import { Button } from "nsh-foundation/native";
import { Collapsible } from "nsh/base";

export function Example() {
  const open = signal(true);
  return (
    <View class="gap-3 w-full max-w-96">
      <Button variant="ghost" onPress={() => open.set(!open())}>
        <Text>{open() ? "⌄" : "›"} Workspace</Text>
      </Button>
      <Collapsible open={open()}>
        <View class="gap-2 p-2">
          <Text>Inbox</Text>
          <Text>Projects</Text>
        </View>
      </Collapsible>
      <Text>{open() ? "Expanded" : "Collapsed"}</Text>
    </View>
  );
}
