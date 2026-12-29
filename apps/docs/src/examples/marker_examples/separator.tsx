import { View, Text } from "nsh";
import { Separator } from "nsh-foundation/native";

export function Example() {
  return (
    <View class="gap-3 w-full max-w-96">
      <View class="rounded-xl p-3 gap-2 bg-accent self-start">
        <Text class="font-medium">Live</Text>
        <Separator />
      </View>
    </View>
  );
}
