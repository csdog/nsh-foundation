import { View, Text, signal } from "nsh";
import { ContextMenu, MenuItem, MenuSeparator } from "nsh/base";

export function Example() {
  const status = signal("");
  const person = signal("Pedro Duarte");
  return (
    <View class="gap-3 w-full max-w-96">
      <ContextMenu
        trigger={
          <View class="border border-dashed border-border rounded-xl items-center justify-center w-full h-44">
            <Text>Right click or long press here</Text>
          </View>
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
      </ContextMenu>
      <Text class="text-sm text-muted-foreground">{status()}</Text>
    </View>
  );
}
