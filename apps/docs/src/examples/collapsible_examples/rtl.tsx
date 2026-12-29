import { View, Text, signal } from "nsh";
import { Button } from "nsh-foundation/native";
import { Collapsible } from "nsh/base";

export function Example() {
  const open = signal(false);
  return (
    <View style={{ direction: "rtl" }} class="gap-3 w-full max-w-96">
      <Button variant="ghost" onPress={() => open.set(!open())}>
        <Text>{open() ? "⌄" : "›"} Repositories</Text>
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
