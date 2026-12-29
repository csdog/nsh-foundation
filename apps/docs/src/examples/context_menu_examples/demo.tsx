import { View, Text, signal } from "nsh";
import { ContextMenu, MenuItem, MenuSeparator, Submenu } from "nsh/base";

export function Example() {
  const status = signal("");
  const bookmarks = signal(true);
  const urls = signal(false);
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
        <MenuItem
          class="flex-row items-center gap-4 py-2 px-3 rounded-md hover:bg-accent"
          onSelect={() => status.set("Back")}
        >
          <Text>Back</Text>
          <Text class="text-xs text-muted-foreground">⌘[</Text>
        </MenuItem>
        <MenuItem
          class="flex-row items-center gap-4 py-2 px-3 rounded-md hover:bg-accent"
          disabled
          onSelect={() => status.set("Forward")}
        >
          <Text>Forward</Text>
          <Text class="text-xs text-muted-foreground">⌘]</Text>
        </MenuItem>
        <MenuItem
          class="flex-row items-center gap-4 py-2 px-3 rounded-md hover:bg-accent"
          onSelect={() => status.set("Reload")}
        >
          <Text>Reload</Text>
          <Text class="text-xs text-muted-foreground">⌘R</Text>
        </MenuItem>
        <Submenu
          trigger={
            <View class="flex-row items-center gap-2">
              <Text>More Tools</Text>
              <Text>›</Text>
            </View>
          }
        >
          <MenuItem
            class="flex-row items-center gap-4 py-2 px-3 rounded-md hover:bg-accent"
            onSelect={() => status.set("Save Page...")}
          >
            <Text>Save Page...</Text>
          </MenuItem>
          <MenuItem
            class="flex-row items-center gap-4 py-2 px-3 rounded-md hover:bg-accent"
            onSelect={() => status.set("Create Shortcut...")}
          >
            <Text>Create Shortcut...</Text>
          </MenuItem>
          <MenuItem
            class="flex-row items-center gap-4 py-2 px-3 rounded-md hover:bg-accent"
            onSelect={() => status.set("Name Window...")}
          >
            <Text>Name Window...</Text>
          </MenuItem>
          <MenuSeparator />
          <MenuItem
            class="flex-row items-center gap-4 py-2 px-3 rounded-md hover:bg-accent"
            onSelect={() => status.set("Developer Tools")}
          >
            <Text>Developer Tools</Text>
          </MenuItem>
          <MenuSeparator />
          <MenuItem
            class="flex-row items-center gap-4 py-2 px-3 rounded-md hover:bg-accent"
            destructive
            onSelect={() => status.set("Delete")}
          >
            <Text>Delete</Text>
          </MenuItem>
        </Submenu>
        <MenuSeparator />
        <MenuItem
          checked={bookmarks()}
          closeOnSelect={false}
          onSelect={() => bookmarks.set(!bookmarks())}
        >
          <Text>Show Bookmarks</Text>
        </MenuItem>
        <MenuItem
          checked={urls()}
          closeOnSelect={false}
          onSelect={() => urls.set(!urls())}
        >
          <Text>Show Full URLs</Text>
        </MenuItem>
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
