import { View, Text, signal } from "nsh";
import { ContextMenu, MenuItem, MenuSeparator } from "nsh/base";

export function Example() {
  const status = signal("");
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
        <Text class="text-xs font-medium">Navigation</Text>
        <MenuItem
          class="flex-row items-center gap-4 py-2 px-3 rounded-md hover:bg-accent"
          onSelect={() => status.set("Back")}
        >
          <Text>Back</Text>
        </MenuItem>
        <MenuItem
          class="flex-row items-center gap-4 py-2 px-3 rounded-md hover:bg-accent"
          disabled
          onSelect={() => status.set("Forward")}
        >
          <Text>Forward</Text>
        </MenuItem>
        <MenuItem
          class="flex-row items-center gap-4 py-2 px-3 rounded-md hover:bg-accent"
          onSelect={() => status.set("Reload")}
        >
          <Text>Reload</Text>
        </MenuItem>
        <MenuSeparator />
        <Text class="text-xs">Page</Text>
        <MenuItem
          class="flex-row items-center gap-4 py-2 px-3 rounded-md hover:bg-accent"
          onSelect={() => status.set("Save Page...")}
        >
          <Text>Save Page...</Text>
        </MenuItem>
      </ContextMenu>
      <Text class="text-sm text-muted-foreground">{status()}</Text>
    </View>
  );
}
