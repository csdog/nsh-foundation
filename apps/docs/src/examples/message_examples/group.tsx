import { View, Text } from "nsh";

export function Example() {
  return (
    <View class="gap-3 w-full max-w-96">
      <View class="rounded-xl p-3 gap-2 ">
        <Text class="font-medium">Sofia</Text>
        <Text>The release is ready for review.</Text>
      </View>
      <View class="p-2 rounded-lg bg-secondary self-end">
        <Text>Next steps</Text>
      </View>
    </View>
  );
}
