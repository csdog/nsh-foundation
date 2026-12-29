import { View, signal, Text } from "nsh";
import { Slider } from "nsh-foundation/native";
export function Example() {
  const values = signal([10, 20, 70]);
  return (
    <View class="w-full max-w-80 gap-2">
      <Slider
        values={values()}
        onChange={({ values: next }) => values.set(next)}
        step={10}
      />
      <Text>{values().join(" / ")}</Text>
    </View>
  );
}
