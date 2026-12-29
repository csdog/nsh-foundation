import { View, Text, signal } from "nsh";
import { DatePicker, Input } from "nsh/base";

export function Example() {
  const date = signal("");
  const query = signal("");
  function parse(text: string) {
    query.set(text);
    if (!text.trim()) {
      date.set("");
      return;
    }
    const match = /^(today|tomorrow|in (\d+) days?)$/i.exec(text.trim());
    if (!match) return;
    const day = new Date();
    day.setDate(
      day.getDate() +
        (match[2]
          ? Number(match[2])
          : match[1].toLowerCase() === "tomorrow"
            ? 1
            : 0),
    );
    date.set(
      [
        day.getFullYear(),
        String(day.getMonth() + 1).padStart(2, "0"),
        String(day.getDate()).padStart(2, "0"),
      ].join("-"),
    );
  }

  return (
    <View class="gap-3 w-full max-w-96">
      <Input
        placeholder="Try tomorrow or in 3 days"
        value={query()}
        onChange={({ value }) => parse(value)}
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
