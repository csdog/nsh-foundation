import { View, Text, signal } from "nsh";
import { Calendar } from "nsh/base";

export function Example() {
  const date = signal("");
  return (
    <View class="gap-3 w-full max-w-96">
      <Calendar
        range
        defaultValue={["2026-06-01", "2026-06-08"]}
        onChange={({ value }) => date.set(String(value ?? ""))}
      />
      <Text>{date()}</Text>
    </View>
  );
}
