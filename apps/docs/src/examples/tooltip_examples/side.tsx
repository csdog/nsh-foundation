import { View, Text } from "nsh";
import { Button } from "nsh-foundation/native";
import { Tooltip } from "nsh/base";

export function Example() {
  return (
    <View class="gap-3 w-full max-w-96">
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
      <View
        tooltip={
          <Tooltip placement="bottom">
            <Text>Add to library</Text>
          </Tooltip>
        }
      >
        <Button variant="outline">
          <Text>Hover me</Text>
        </Button>
      </View>
      <View
        tooltip={
          <Tooltip placement="left">
            <Text>Add to library</Text>
          </Tooltip>
        }
      >
        <Button variant="outline">
          <Text>Hover me</Text>
        </Button>
      </View>
      <View
        tooltip={
          <Tooltip placement="right">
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
