import { View, Text } from "nsh";
import { Button } from "nsh-foundation/native";
import { Menu, MenuItem, MenuSeparator } from "nsh/base";

export function Example() {
  return (
    <View class="gap-3 w-full max-w-96">
      <Menu
        trigger={
          <Button>
            <Text>Account</Text>
          </Button>
        }
      >
        <MenuItem>
          <Text>Profile</Text>
        </MenuItem>
        <MenuSeparator />
        <MenuItem>
          <Text>Sign out</Text>
        </MenuItem>
      </Menu>
    </View>
  );
}
