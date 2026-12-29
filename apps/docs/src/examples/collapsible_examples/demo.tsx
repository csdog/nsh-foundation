import { View, Text, signal } from "nsh";
import { Button } from "nsh-foundation/native";
import { Collapsible } from "nsh/base";

export function Example() {
  const open = signal(true);
  return (
    <View class="gap-3 w-full max-w-96">
      <Button variant="ghost" onPress={() => open.set(!open())}>
        <Text>{open() ? "⌄" : "›"} @team · 2 projects</Text>
      </Button>
      <Collapsible open={open()}>
        <View class="gap-2 p-2">
          <Text>@team/design</Text>
          <Text>@team/docs</Text>
        </View>
      </Collapsible>
    </View>
  );
}
