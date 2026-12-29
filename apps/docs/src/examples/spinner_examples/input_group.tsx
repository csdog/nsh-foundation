import { View } from "nsh";
import { Spinner } from "nsh-foundation/native";
import { Input } from "nsh/base";

export function Example() {
  return (
    <View class="gap-3 w-full max-w-96">
      <View class="flex-row items-center gap-2">
        <Input
          class="border border-border rounded-md px-3 py-2"
          placeholder="Email address"
          keyboardType="email-address"
        />
        <Spinner size={16} />
      </View>
    </View>
  );
}
