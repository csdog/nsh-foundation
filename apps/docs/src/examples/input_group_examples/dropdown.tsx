import { View, Text, signal } from "nsh";
import { Button } from "nsh-foundation/native";
import { Input, Menu, MenuItem } from "nsh/base";

export function Example() {
  const value = signal("");
  return (
    <View class="gap-3 w-full max-w-96">
      <View class="gap-2 border border-border p-2 rounded-lg flex-row items-center">
        <Text>@</Text>
        <Input
          accessibilityLabel="Email"
          placeholder="Email address"
          class="border border-border p-2 rounded-md flex-1"
          value={value()}
          onChange={({ value: text }) => value.set(text)}
        />
        <Menu
          trigger={
            <Button>
              <Text>Options</Text>
            </Button>
          }
        >
          <MenuItem onSelect={() => value.set("")}>
            <Text>Reset</Text>
          </MenuItem>
        </Menu>
      </View>
    </View>
  );
}
