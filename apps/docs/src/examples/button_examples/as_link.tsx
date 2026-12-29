import { View, Text } from "nsh";
import { Link } from "nsh/base";

export function Example() {
  return (
    <View class="gap-3 w-full max-w-96">
      <Link href="https://nsh.dev/">
        <Text>Read docs</Text>
      </Link>
    </View>
  );
}
