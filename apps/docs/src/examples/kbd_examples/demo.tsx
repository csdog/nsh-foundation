import { View } from "nsh";
import { Kbd } from "nsh-foundation/native";

export function Example() {
  return (
    <View class="gap-3 w-full max-w-96">
      <Kbd text="⌘ K" />
    </View>
  );
}
