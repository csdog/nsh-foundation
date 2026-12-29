import { View, Text } from "nsh";
import { Kbd } from "nsh-foundation/native";
import { Tooltip } from "nsh/base";

export function Example() {
  return (
    <View class="gap-3 w-full max-w-96">
      <View
        tooltip={
          <Tooltip>
            <Kbd text="⌘ K" />
          </Tooltip>
        }
      >
        <Text>Search</Text>
      </View>
    </View>
  );
}
