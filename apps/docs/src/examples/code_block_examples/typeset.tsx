import { View, Text } from "nsh";
import { CodeBlock } from "nsh-foundation/native";

export function Example() {
  const source = 'fn main() {\n    println!("Hello, world!");\n}';
  return (
    <View class="gap-3 w-full max-w-96">
      <Text class="font-bold">Hello, world!</Text>
      <CodeBlock source={source} />
    </View>
  );
}
