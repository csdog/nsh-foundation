import { View, Text, signal } from "nsh";
import { Button } from "nsh-foundation/native";
import { Collapsible } from "nsh/base";

export function Example() {
  const expanded = signal(false);
  return (
    <View class="gap-3 w-full max-w-96">
      <View class="rounded-xl p-3 gap-2 bg-muted self-start">
        <Text class="font-medium">Can we meet on Tuesday?</Text>
        <Collapsible open={expanded()}>
          <Text>
            We can go through the release checklist and review next steps.
          </Text>
        </Collapsible>
        <Button variant="ghost" onPress={() => expanded.set(!expanded())}>
          <Text>{expanded() ? "Show less" : "Show more"}</Text>
        </Button>
      </View>
    </View>
  );
}
