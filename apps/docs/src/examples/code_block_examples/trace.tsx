import { View, Text, signal } from "nsh";
import { Button, CodeBlock } from "nsh-foundation/native";

export function Example() {
  const source = 'fn main() {\n    println!("Hello, world!");\n}';
  const expanded = signal(false);
  return (
    <View class="gap-3 w-full max-w-96">
      <CodeBlock source={source} limit={expanded() ? null : 2} />
      <Button onPress={() => expanded.set(!expanded())}>
        <Text>{expanded() ? "Show less" : "Show more"}</Text>
      </Button>
    </View>
  );
}
