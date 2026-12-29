import { View, Text, Scroll } from "nsh";

export function Example() {
  return (
    <View style={{ direction: "rtl" }} class="gap-3 w-full max-w-96">
      <Scroll class="h-48 w-full">
        <View class="gap-1">
          {Array.from({ length: 30 }, (_, i) => (
            <Text class="p-2">Tag {i + 1}</Text>
          ))}
        </View>
      </Scroll>
    </View>
  );
}
