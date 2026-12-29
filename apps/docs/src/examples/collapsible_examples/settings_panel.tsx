import { View, Text, signal } from "nsh";
import { Button } from "nsh-foundation/native";
import { Collapsible, Select } from "nsh/base";

export function Example() {
  const selection = signal("");
  const items = [
    { value: "apple", title: "Apple" },
    { value: "pear", title: "Pear" },
    { value: "lime", title: "Lime" },
  ];
  const open = signal(false);
  return (
    <View class="gap-3 w-full max-w-96">
      <Button variant="ghost" onPress={() => open.set(!open())}>
        <Text>{open() ? "⌄" : "›"} Notification settings</Text>
      </Button>
      <Collapsible open={open()}>
        <View class="gap-2 p-2">
          <Select
            trigger={
              <View class="border border-border px-3 py-2 rounded-md">
                <Text>
                  {items.find((item) => item.value === selection())?.title ??
                    "Select a fruit"}
                </Text>
              </View>
            }
            popupClass="bg-popover border border-border p-1 rounded-md"
            itemClass="p-2 rounded-sm hover:bg-accent"
            onChange={({ value }) => selection.set(value ?? "")}
            placeholder="Choose fruit"
            items={items}
          />
        </View>
      </Collapsible>
    </View>
  );
}
