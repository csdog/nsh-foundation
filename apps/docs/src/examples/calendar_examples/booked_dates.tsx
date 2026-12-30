import { View, Text, signal } from "nsh";
import { Calendar } from "nsh/base";

export function Example() {
  const date = signal("");
  return (
    <View class="gap-3 w-full max-w-96">
      <Calendar
        disabledMatcher={(date) => ["2026-06-12", "2026-06-13"].includes(date)}
        defaultMonth="2026-06-01"
        onChange={({ value }) => date.set(String(value ?? ""))}
      />
      <Text>{date()}</Text>
    </View>
  );
}
