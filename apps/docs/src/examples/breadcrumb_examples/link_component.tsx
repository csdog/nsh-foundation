import { View, Text, signal } from "nsh";
import { Link } from "nsh/base";

export function Example() {
  const path = signal("Components");
  return (
    <View class="gap-3 w-full max-w-96">
      <View class="flex-row items-center gap-2">
        <Link href="https://nsh.dev/">
          <Text>Home</Text>
        </Link>
        <Text class="text-muted-foreground">/</Text>
        <Text>Docs</Text>
        <Text class="text-muted-foreground">/</Text>
        <Text>{path()}</Text>
      </View>
    </View>
  );
}
