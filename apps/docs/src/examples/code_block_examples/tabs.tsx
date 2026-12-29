import { View, Text, signal } from "nsh";
import { Button, CodeBlock } from "nsh-foundation/native";

export function Example() {
  const source = 'fn main() {\n    println!("Hello, world!");\n}';
  const rust = signal(true);
  return (
    <View class="gap-3 w-full max-w-96">
      <View class="flex-row items-center gap-2">
        <Button onPress={() => rust.set(true)}>
          <Text>Rust</Text>
        </Button>
        <Button onPress={() => rust.set(false)}>
          <Text>TypeScript</Text>
        </Button>
      </View>
      <CodeBlock
        language={rust() ? "rust" : "typescript"}
        source={rust() ? source : 'console.log("Hello")'}
      />
    </View>
  );
}
