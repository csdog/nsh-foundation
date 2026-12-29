import { View, Text, signal, Picker } from "nsh";
import { Button } from "nsh-foundation/native";

export function Example() {
  const value = signal("");
  return (
    <View class="gap-3 w-full max-w-96">
      <Button
        onPress={() => {
          void Picker.pickFiles().then((files) =>
            value.set(files[0]?.name ?? ""),
          );
        }}
      >
        <Text>Choose file</Text>
      </Button>
      <Text>{value()}</Text>
    </View>
  );
}
