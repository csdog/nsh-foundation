import { View, Text } from "nsh";

export function Example() {
  return (
    <View class="gap-3 w-full max-w-96">
      <View class="rounded-xl p-3 gap-2 border border-border">
        <View class="flex-row items-center gap-2">
          <Text>PDF</Text>
          <Text class="font-medium">brief.pdf</Text>
        </View>
      </View>
      <View class="p-2 rounded-lg bg-secondary self-end">
        <Text>notes.txt</Text>
      </View>
    </View>
  );
}
