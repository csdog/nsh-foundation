import { View, Text } from "nsh";
import { Separator } from "nsh-foundation/native";

export function Example() {
  return (
    <View class="gap-3 w-full max-w-96">
      <View class="flex-row items-center gap-2">
        <Text>Blog</Text>
        <Separator vertical />
        <Text>Docs</Text>
      </View>
    </View>
  );
}
