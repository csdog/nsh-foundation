import { View, Text } from "nsh";
import { Badge } from "nsh-foundation/native";

export function Example() {
  return (
    <View class="gap-3 w-full max-w-96">
      <Badge variant="default">
        <Text>＋ Add</Text>
      </Badge>
    </View>
  );
}
