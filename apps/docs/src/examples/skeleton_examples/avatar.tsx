import { View } from "nsh";

export function Example() {
  return (
    <View class="gap-3 w-full max-w-96">
      <View class="flex-row items-center gap-2">
        <View class="size-10 bg-muted rounded-full animate-pulse"></View>
        <View class="h-4 flex-1 bg-muted rounded-md animate-pulse"></View>
      </View>
    </View>
  );
}
