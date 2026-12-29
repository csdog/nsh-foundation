import { View } from "nsh";
import { Trace, TraceLine } from "nsh-foundation/native";
export function Example() {
  return (
    <View class="w-full max-w-96">
      <Trace>
        <TraceLine title="Read apps/v4/lib/docs.ts" />
      </Trace>
    </View>
  );
}
