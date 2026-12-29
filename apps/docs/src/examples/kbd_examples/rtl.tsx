import { View } from "nsh";
import { Kbd } from "nsh-foundation/native";

export function Example() {
  return (
    <View style={{ direction: "rtl" }} class="gap-3 w-full max-w-96">
      <Kbd text="⌘ K" />
    </View>
  );
}
