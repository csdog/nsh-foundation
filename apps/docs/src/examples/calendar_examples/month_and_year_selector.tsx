import { View, Text, signal } from "nsh";
import { Calendar } from "nsh/base";

export function Example() {
  const date = signal("");
  return (
    <View class="gap-3 w-full max-w-96">
      <Calendar
        yearRange={[2000, 2040]}
        onChange={({ value }) => date.set(String(value ?? ""))}
      />
      <Text>{date()}</Text>
    </View>
  );
}
