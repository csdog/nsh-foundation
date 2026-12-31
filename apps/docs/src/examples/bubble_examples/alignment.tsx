import { View, Text } from "nsh";

export function Example() {
  return (
    <View class="w-full max-w-96 gap-8 py-12">
      <View class="max-w-[80%] self-start rounded-3xl bg-muted px-3 py-2.5">
        <Text class="text-sm text-foreground">This bubble is aligned to the start. This is the default alignment.</Text>
      </View>
      <View class="max-w-[80%] self-end rounded-3xl bg-primary px-3 py-2.5">
        <Text class="text-sm text-primary-foreground">This bubble is aligned to the end. Use this for user messages.</Text>
      </View>
    </View>
  );
}
