import { View, Text } from "nsh";
import { Button } from "nsh-foundation/native";

export function Example() {
  return (
    <View class="gap-3 w-full max-w-96">
      <Button loading>
        <Text>Please wait</Text>
      </Button>
    </View>
  );
}
