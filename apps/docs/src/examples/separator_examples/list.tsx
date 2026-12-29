import { View, Text } from "nsh";
import { Separator } from "nsh-foundation/native";

export function Example() {
  return (
    <View class="gap-3 w-full max-w-96">
      <Text>Account</Text>
      <Separator />
      <Text>Settings</Text> <Separator />
      <Text>Sign out</Text>
    </View>
  );
}
