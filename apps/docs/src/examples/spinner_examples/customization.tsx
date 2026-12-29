import { View } from "nsh";
import { Spinner } from "nsh-foundation/native";

export function Example() {
  return (
    <View class="gap-3 w-full max-w-96">
      <Spinner class="text-blue-600" size={24} />
    </View>
  );
}
