import { View, Text, signal } from "nsh";
import { Button } from "nsh-foundation/native";
import { Menu, MenuItem, MenuSeparator } from "nsh/base";

export function Example() {
  const status = signal("");
  const bookmarks = signal(true);
  const urls = signal(false);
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
          </Menu>
        ))}
      </View>
      <Text class="text-sm text-muted-foreground">{status()}</Text>
    </View>
  );
}
