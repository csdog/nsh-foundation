import { View, Text } from "nsh";
import { Badge } from "nsh-foundation/native";

export function Example() {
  return (
    <View class="gap-3 w-full max-w-96">
      <View class="flex-row items-center gap-2">
        <Badge variant="default">
          <Text>default</Text>
        </Badge>
        <Badge variant="secondary">
          <Text>secondary</Text>
        </Badge>
        <Badge variant="outline">
          <Text>outline</Text>
        </Badge>
        <Badge variant="ghost">
          <Text>ghost</Text>
        </Badge>
        <Badge variant="destructive">
          <Text>destructive</Text>
        </Badge>
        <Badge variant="link">
          <Text>link</Text>
        </Badge>
      </View>
    </View>
  );
}
