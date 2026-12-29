import { View } from "nsh";
import { CodeBlock } from "nsh-foundation/native";

export function Example() {
  const source = 'fn main() {\n    println!("Hello, world!");\n}';
  return (
    <View style={{ direction: "rtl" }} class="gap-3 w-full max-w-96">
      <CodeBlock source={source} />
    </View>
  );
}
