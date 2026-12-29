import { View, Text } from "nsh";
import { Trace, TraceLine } from "nsh-foundation/native";
export function Example() {
  return (
    <View class="w-full max-w-96">
      <Trace>
        <TraceLine title="Reviewed the CI failure" collapsible defaultOpen>
          <Text>
            The frozen install rejected a changed dependency. Updating the
            lockfile will restore reproducible builds.
          </Text>
        </TraceLine>
      </Trace>
    </View>
  );
}
