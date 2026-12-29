import { View, Text } from "nsh";
import { Button, Kbd } from "nsh-foundation/native";

export function Example() {
  return (
    <View class="gap-3 w-full max-w-96">
      <Button variant="outline">
        <Text>Search</Text>
        <Kbd text="⌘ K" />
      </Button>
    </View>
  );
}
