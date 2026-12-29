import { View } from "nsh";
import { Trace, TraceLine } from "nsh-foundation/native";
export function Example() {
  return (
    <View class="w-full max-w-96">
      <Trace>
        <TraceLine title="Searched for minimumReleaseAge" />
        <TraceLine title="Read pnpm-workspace.yaml" />
        <TraceLine title="Ran pnpm install" />
      </Trace>
    </View>
  );
}
