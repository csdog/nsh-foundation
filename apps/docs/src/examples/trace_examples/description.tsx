import { View } from "nsh";
import { Trace, TraceLine } from "nsh-foundation/native";
export function Example() {
  return (
    <View class="w-full max-w-96">
      <Trace>
        <TraceLine title="Read docs.ts" description="Found the page registry" />
        <TraceLine
          title="Checked dependencies"
          description="No changes required"
        />
      </Trace>
    </View>
  );
}
