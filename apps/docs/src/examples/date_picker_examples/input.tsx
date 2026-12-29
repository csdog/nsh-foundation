import { View, Text, signal } from "nsh";
import { DatePicker, Input } from "nsh/base";

export function Example() {
  const date = signal("");
  return (
    <View class="gap-3 w-full max-w-96">
      <Input
        placeholder="YYYY-MM-DD"
        value={date()}
        onChange={({ value }) => date.set(value)}
      />
      <DatePicker
        trigger={
          <View class="border border-border px-3 py-2 rounded-md">
            <Text>{date() || "Pick a date"}</Text>
          </View>
        }
        popupClass="bg-popover border border-border rounded-lg p-3"

        value={date() || null}
        onChange={({ value }) =>
          date.set(Array.isArray(value) ? value.join(" – ") : (value ?? ""))
        }
      />
    </View>
  );
}
