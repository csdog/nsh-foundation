import { View, Text } from "nsh";
import { Badge, Spinner } from "nsh-foundation/native";

export function Example() {
  return (
    <View class="gap-3 w-full max-w-96">
      <View class="flex-row items-center gap-2">
        <Spinner size={16} />
        <Badge variant="default">
          <Text>Loading</Text>
        </Badge>
      </View>
    </View>
  );
}
