import { View, Text, signal } from "nsh";
import { Button } from "nsh-foundation/native";

export function Example() {
  const path = signal("Components");
  return (
    <View style={{ direction: "rtl" }} class="gap-3 w-full max-w-96">
      <View class="flex-row items-center gap-2">
        <Button variant="link" onPress={() => path.set("Home")}>
          <Text>Home</Text>
        </Button>
        <Text class="text-muted-foreground">/</Text>
        <Text>Docs</Text>
        <Text class="text-muted-foreground">/</Text>
        <Text>{path()}</Text>
      </View>
    </View>
  );
}
