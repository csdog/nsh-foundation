import { View, Text } from "nsh";
import { Link } from "nsh/base";

export function Example() {
  return (
    <View class="gap-3 w-full max-w-96">
      <View class="rounded-xl p-3 gap-2 border border-border">
        <Text class="font-medium">Project settings</Text>
        <Link href="https://nsh.dev/">
          <Text>Documentation</Text>
        </Link>
      </View>
    </View>
  );
}
