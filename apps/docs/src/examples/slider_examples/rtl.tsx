import { View, Text, signal } from "nsh";
import { Button, Slider } from "nsh-foundation/native";

export function Example() {
  const language = signal("Arabic");
  const values = signal([75]);
  return (
    <View class="w-full max-w-80 gap-4">
      <View class="flex-row flex-wrap justify-center gap-1">
        {["English", "Arabic", "Hebrew"].map((name) => (
          <Button
            variant="outline"
            accessibilityState={{ selected: language() === name }}
            onPress={() => language.set(name)}
          >
            <Text>{name}</Text>
          </Button>
        ))}
      </View>
      <Slider
        labels={["Volume"]}
        rtl={language() !== "English"}
        values={values()}
        onChange={({ values: next }) => values.set(next)}
      />
    </View>
  );
}
