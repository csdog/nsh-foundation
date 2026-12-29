import { View } from "nsh";
import { CodeBlock } from "nsh-foundation/native";

export function Example() {
  const source = "- let limit = 5;\n+ let limit = 10;";
  return (
    <View class="gap-3 w-full max-w-96">
      <CodeBlock source={source} diff />
    </View>
  );
}
