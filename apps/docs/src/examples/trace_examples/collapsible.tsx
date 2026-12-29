import { View, Text } from "nsh";
import { Trace, TraceLine } from "nsh-foundation/native";
export function Example() {
  return (
    <View class="w-full max-w-96">
      <Trace>
        <TraceLine title="Ran pnpm --version" collapsible>
          <Text>10.18.0</Text>
        </TraceLine>
      </Trace>
    </View>
  );
}
