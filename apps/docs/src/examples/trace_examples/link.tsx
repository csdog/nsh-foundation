import { View, Text } from "nsh";
import { Link } from "nsh/base";

export function Example() {
  return (
    <View class="gap-3 w-full max-w-96">
      <View class="rounded-xl p-3 gap-2 ">
        <Text class="font-medium">Read project files</Text>
        <Link href="https://nsh.dev/">
          <Text>Documentation</Text>
        </Link>
      </View>
    </View>
  );
}
