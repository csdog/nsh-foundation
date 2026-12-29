import { View, Text, Scroll } from "nsh";

export function Example() {
  return (
    <View class="gap-3 w-full max-w-96">
      <Scroll class="h-48 w-full" horizontal>
        <View class="flex-row">
          {Array.from({ length: 30 }, (_, i) => (
            <Text class="p-2">Tag {i + 1}</Text>
          ))}
        </View>
      </Scroll>
    </View>
  );
}
