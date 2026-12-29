import { View, Text, signal } from "nsh";
import { Button } from "nsh-foundation/native";
import { Menu, MenuItem, MenuSeparator } from "nsh/base";

export function Example() {
  const status = signal("");
  const person = signal("Pedro Duarte");
  return (
    <View class="gap-3 w-full max-w-96">
      <View class="flex-row items-center gap-2">
        {["File", "Edit", "View"].map((title) => (
          <Menu
            trigger={
              <Button variant="ghost">
                <Text>{title}</Text>
              </Button>
            }
            popupClass="bg-popover border border-border rounded-lg p-1 min-w-48"
          >
            <MenuSeparator />
            <Text class="text-xs">People</Text>
            {["Pedro Duarte", "Colm Tuite"].map((name) => (
              <MenuItem
                role="menuitemradio"
                checked={person() === name}
                onSelect={() => person.set(name)}
              >
                <Text>{name}</Text>
              </MenuItem>
            ))}
          </Menu>
        ))}
      </View>
      <Text class="text-sm text-muted-foreground">{status()}</Text>
    </View>
  );
}
