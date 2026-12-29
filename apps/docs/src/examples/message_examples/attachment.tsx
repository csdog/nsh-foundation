import { View, Text } from "nsh";

export function Example() {
  return (
    <View class="gap-3 w-full max-w-96">
      <View class="rounded-xl p-3 gap-2 ">
        <View class="flex-row items-center gap-2">
          <Text>PDF</Text>
          <Text class="font-medium">Sofia</Text>
        </View>
        <Text>The release is ready for review.</Text>
      </View>
    </View>
  );
}
