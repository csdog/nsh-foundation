import { View, Text } from "nsh";

export function Example() {
  return (
    <View class="gap-3 w-full max-w-96">
      <View class="rounded-xl p-3 gap-2 bg-accent self-start">
        <View class="flex-row items-center gap-2">
          <Text>↗</Text>
          <Text class="font-medium">Live</Text>
        </View>
      </View>
    </View>
  );
}
