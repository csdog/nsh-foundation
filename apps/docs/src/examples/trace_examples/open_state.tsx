import { View, Text, signal } from "nsh";
import { Trace, TraceLine, Button } from "nsh-foundation/native";
import { Collapsible } from "nsh/base";

export function Example() {
  const expanded = signal(true);
  return (
    <View class="gap-3 w-full max-w-96">
      <View class="rounded-xl p-3 gap-2 ">
        <Trace>
          <TraceLine title="Read project files" />
          <TraceLine title="Ran pnpm install" description="Completed in 2s" />
        </Trace>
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
