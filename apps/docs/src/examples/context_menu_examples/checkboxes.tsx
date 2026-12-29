import { View, Text, signal } from "nsh";
import { ContextMenu, MenuItem, MenuSeparator } from "nsh/base";

export function Example() {
  const status = signal("");
  const bookmarks = signal(true);
  const urls = signal(false);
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
      </ContextMenu>
      <Text class="text-sm text-muted-foreground">{status()}</Text>
    </View>
  );
}
