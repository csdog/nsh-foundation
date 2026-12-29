import { View, Text } from "nsh";
import { Trace, TraceLine } from "nsh-foundation/native";
export function Example() {
  return (
    <View class="w-full max-w-96">
      <Trace>
        <TraceLine title="Update dependency metadata" collapsible defaultOpen>
          <TraceLine title="package.json +1 −1" collapsible>
            <Text>− version: 1.0.0 + version: 1.0.1</Text>
          </TraceLine>
          <TraceLine title="pnpm-lock.yaml +1 −1" collapsible>
            <Text>Updated the locked version to 1.0.1</Text>
          </TraceLine>
        </TraceLine>
      </Trace>
    </View>
  );
}
