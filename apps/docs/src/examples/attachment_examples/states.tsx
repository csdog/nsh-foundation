import { View, Text } from "nsh";

export function Example() {
  return (
    <View class="gap-3 w-full max-w-96">
      <View class="rounded-xl p-3 gap-2 border border-border">
        <View class="flex-row items-center gap-2">
          <Text>PDF</Text>
          <Text class="font-medium">brief.pdf</Text>
        </View>
        <Text class="text-sm text-muted-foreground">Uploading…</Text>
      </View>
    </View>
  );
}
