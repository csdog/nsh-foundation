import { View, Text } from "nsh";
import { Badge, Spinner } from "nsh-foundation/native";

export function Example() {
  return (
    <View class="gap-3 w-full max-w-96">
      <Badge>
        <Text>Syncing</Text>
      </Badge>
      <Spinner size={16} />
    </View>
  );
}
