import { View, signal, cleanup } from "nsh";
import { CodeBlock } from "nsh-foundation/native";

export function Example() {
  const source = 'fn main() {\n    println!("Hello, world!");\n}';
  const length = signal(0);
  const timer = setInterval(() => {
    if (length() >= source.length) clearInterval(timer);
    else length.set(length() + 1);
  }, 70);
  cleanup(() => clearInterval(timer));
  return (
    <View class="gap-3 w-full max-w-96">
      <CodeBlock source={source.slice(0, length())} />
    </View>
  );
}
