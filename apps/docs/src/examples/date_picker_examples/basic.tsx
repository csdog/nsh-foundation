import { View, Text, signal } from "nsh";
import { DatePicker } from "nsh/base";

export function Example() {
  const date = signal("2026-02-10");
  return (
    <View class="gap-3 w-full max-w-96">
      <DatePicker
        trigger={
          <View class="border border-border px-3 py-2 rounded-md">
            <Text>{date() || "Pick a date"}</Text>
          </View>
        }
        popupClass="bg-popover border border-border rounded-lg p-3"

        defaultValue="2026-02-10"
        onChange={({ value }) =>
          date.set(Array.isArray(value) ? value.join(" – ") : (value ?? ""))
        }
      />
    </View>
  );
}
