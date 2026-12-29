import { View, Text } from "nsh";
import { Button } from "nsh-foundation/native";
import { Tooltip } from "nsh/base";

export function Example() {
  return (
    <View style={{ direction: "rtl" }} class="gap-3 w-full max-w-96">
      <View
        tooltip={
          <Tooltip placement="top">
            <Text>Add to library</Text>
          </Tooltip>
        }
      >
        <Button variant="outline">
          <Text>Hover me</Text>
        </Button>
      </View>
    </View>
  );
}
