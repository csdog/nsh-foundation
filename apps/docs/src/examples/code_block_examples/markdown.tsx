import { View } from "nsh";
import { TextView } from "nsh/base";

export function Example() {
  const source = 'fn main() {\n    println!("Hello, world!");\n}';
  return (
    <View class="gap-3 w-full max-w-96">
      <TextView markdown={"# Example\n\n```rust\n" + source + "\n```"} />
    </View>
  );
}
