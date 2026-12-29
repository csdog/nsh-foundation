import { View } from "nsh";
import { Spinner } from "nsh-foundation/native";

export function Example() {
  return (
    <View style={{ direction: "rtl" }} class="gap-3 w-full max-w-96">
      <Spinner size={16} />
    </View>
  );
}
