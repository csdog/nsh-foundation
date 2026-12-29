import { View, Text } from "nsh";
import { Link } from "nsh/base";

import { Badge } from "nsh-foundation/native";
export function Example() {
  return (
    <View class="gap-3 w-full max-w-96">
      <Link href="https://nsh.dev/">
        <Badge variant="link">
          <Text>Visit</Text>
        </Badge>
      </Link>
    </View>
  );
}
