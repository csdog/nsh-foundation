import { View, signal } from "nsh";
import { Slider } from "nsh-foundation/native";
export function Example() {
  const values = signal([45]);
  return (
    <View style={{ direction: "rtl" }} class="w-full max-w-80 gap-2">
      <Slider
        values={values()}
        onChange={({ values: next }) => values.set(next)}
      />
    </View>
  );
}
