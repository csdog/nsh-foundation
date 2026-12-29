import { View, Text } from "nsh";
import { Tooltip } from "nsh/base";

export function Example() {
  return (
    <View class="gap-3 w-full max-w-96">
      <View class="rounded-xl p-3 gap-2 bg-muted self-start">
        <View
          tooltip={
            <Tooltip>
              <Text>Tuesday, 10 AM</Text>
            </Tooltip>
          }
        >
          <Text class="font-medium">Can we meet on Tuesday?</Text>
        </View>
      </View>
    </View>
  );
}
