import { View, Text } from "nsh";
import { Spinner } from "nsh-foundation/native";

export function Example() {
  return (
    <View class="gap-3 w-full max-w-96">
      <View class="gap-3 rounded-xl border border-border p-4 bg-card">
        <Spinner size={16} />
        <Text>Loading messages…</Text>
      </View>
    </View>
  );
}
