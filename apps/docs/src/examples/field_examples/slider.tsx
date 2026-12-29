import { View, Text, signal } from "nsh";
import { Slider } from "nsh-foundation/native";

export function Example() {
  const values = signal([45]);
  return (
    <View class="gap-3 w-full max-w-96">
      <Text class="text-sm font-medium">Slider</Text>
      <Slider
        values={values()}
        onChange={({ values: next }) => values.set(next)}
      />
    </View>
  );
}
