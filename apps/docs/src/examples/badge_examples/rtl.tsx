import { View, Text } from "nsh";
import { Badge } from "nsh-foundation/native";

export function Example() {
  return (
    <View style={{ direction: "rtl" }} class="gap-3 w-full max-w-96">
      <Badge variant="default">
        <Text>New</Text>
      </Badge>
    </View>
  );
}
