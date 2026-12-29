import { View, Text } from "nsh";

export function Example() {
  return (
    <View class="gap-3 w-full max-w-96">
      <View class="rounded-xl p-3 gap-2 bg-destructive/10 self-start">
        <Text class="font-medium">Can we meet on Tuesday?</Text>
      </View>
      <View class="p-2 rounded-lg bg-secondary self-end">
        <Text>Try again</Text>
      </View>
    </View>
  );
}
