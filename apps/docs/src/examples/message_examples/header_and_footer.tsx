import { View, Text } from "nsh";

export function Example() {
  return (
    <View class="gap-3 w-full max-w-96">
      <View class="rounded-xl p-3 gap-2 ">
        <Text class="font-medium">Sofia</Text>
        <Text>The release is ready for review.</Text>
        <Text class="text-sm text-muted-foreground">10:30 AM</Text>
      </View>
    </View>
  );
}
