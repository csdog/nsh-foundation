import { View } from "nsh";
import { Trace, TraceLine } from "nsh-foundation/native";
export function Example() {
  return (
    <View class="w-full max-w-96">
      <Trace>
        <TraceLine title="Ran pnpm install" />
        <TraceLine title="Failed to run pnpm lint" status="error" />
        <TraceLine title="Running pnpm build" status="running" />
        <TraceLine title="Publish" status="pending" />
      </Trace>
    </View>
  );
}
