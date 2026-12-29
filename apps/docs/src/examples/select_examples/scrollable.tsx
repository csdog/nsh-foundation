import { View, Text, signal } from "nsh";
import { Select } from "nsh/base";

export function Example() {
  const selection = signal("");
  const items = Array.from({ length: 36 }, (_, i) => ({
    value: String(i),
    title: "Option " + (i + 1),
  }));
  return (
    <View class="gap-3 w-full max-w-96">
      <Select
        trigger={
          <View class="border border-border px-3 py-2 rounded-md">
            <Text>
              {items.find((item) => item.value === selection())?.title ??
                "Choose an option"}
            </Text>
          </View>
        }
        popupClass="bg-popover border border-border p-1 rounded-md"
        itemClass="p-2 rounded-sm hover:bg-accent"
        items={items}
        placeholder="Select a fruit"
        onChange={({ value }) => selection.set(value ?? "")}
      />
    </View>
  );
}
