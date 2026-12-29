import { View } from "nsh";
import { Spinner } from "nsh-foundation/native";

export function Example() {
  return (
    <View class="gap-3 w-full max-w-96">
      <Spinner size={12} />
      <Spinner size={24} />
      <Spinner size={36} />
    </View>
  );
}
