import { View, Text } from "nsh";
import { Avatar } from "nsh-foundation/native";

export function Example() {
  return (
    <View class="gap-3 w-full max-w-96">
      <View class="rounded-xl p-3 gap-2 ">
        <View class="flex-row items-center gap-2">
          <Avatar
            name="Sofia"
            src="asset:/@docs/avatar-shadcn.jpg"
            fallback="SF"
          />
          <Text class="font-medium">Sofia</Text>
        </View>
        <Text>The release is ready for review.</Text>
      </View>
    </View>
  );
}
