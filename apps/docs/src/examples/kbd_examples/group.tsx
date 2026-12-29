import { View } from "nsh";
import { Kbd } from "nsh-foundation/native";

export function Example() {
  return (
    <View class="gap-3 w-full max-w-96">
      <View class="flex-row items-center gap-2">
        <Kbd text="⌘" />
        <Kbd text="Shift" />
        <Kbd text="P" />
      </View>
    </View>
  );
}
