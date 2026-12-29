import { View, Text, signal } from "nsh";
import { Button } from "nsh-foundation/native";
import { Menu, MenuItem } from "nsh/base";

export function Example() {
  const selected = signal("");
  return (
    <View class="gap-3 w-full max-w-96">
      <View class="flex-row items-center gap-1">
        <Button onPress={() => selected.set("Save")}>
          <Text>Save</Text>
        </Button>
        <Menu
          trigger={
            <Button>
              <Text>⌄</Text>
            </Button>
          }
        >
          <View class="gap-3 rounded-xl border border-border p-4 bg-card">
            <MenuItem onSelect={() => selected.set("Save as")}>
              <Text>Save as</Text>
            </MenuItem>
          </View>
        </Menu>
      </View>
      <Text>{selected()}</Text>
    </View>
  );
}
