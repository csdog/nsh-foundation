import { View, Text } from "nsh";

export function Example() {
  return (
    <View class="gap-3 w-full max-w-96">
      <View class="rounded-xl p-3 gap-2 ">
        <Text class="font-medium">Read project files</Text>
        <Text class="text-sm text-muted-foreground">
          Read files → Apply changes → Run tests
        </Text>
      </View>
    </View>
  );
}
