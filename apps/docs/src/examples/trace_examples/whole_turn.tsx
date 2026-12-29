import { View, Text } from "nsh";
import { Trace, TraceLine } from "nsh-foundation/native";
export function Example() {
  return (
    <View class="w-full max-w-96">
      <Trace>
        <Text>Why did CI fail?</Text>
        <TraceLine collapsible title="Checked the lockfile">
          <Text>The package version changed.</Text>
        </TraceLine>
        <TraceLine title="Install failed" status="error" />
        <Text>Update the lockfile before running CI again.</Text>
      </Trace>
    </View>
  );
}
