import { View } from "nsh";
import { CodeBlock } from "nsh-foundation/native";

export function Example() {
  const source = "$ cargo test\nRunning tests…\ntest result: ok";
  return (
    <View class="gap-3 w-full max-w-96">
      <CodeBlock source={source} language="bash" />
    </View>
  );
}
