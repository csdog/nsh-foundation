import { View, Text } from "nsh";
import { Trace, TraceLine } from "nsh-foundation/native";
export function Example() {
  return (
    <View class="w-full max-w-96">
      <Trace>
        <TraceLine title="Analyzed build failure" collapsible>
          <Text>The manifest and lockfile disagree.</Text>
        </TraceLine>
        <TraceLine title="Read pnpm-lock.yaml" />
        <TraceLine title="Checked dependency versions" />
      </Trace>
    </View>
  );
}
