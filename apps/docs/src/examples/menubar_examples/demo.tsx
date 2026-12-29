import { View, Text, signal, effect, keymap } from "nsh";
import { Button } from "nsh-foundation/native";
import { Toolbar, Menu, MenuItem } from "nsh/base";

export function Example() {
  const status = signal("");
  const bookmarks = signal(true);
  const urls = signal(false);
  const person = signal("Pedro Duarte");
  const titles = ["File", "Edit", "View", "Profiles"];
  const active = signal(-1);
  effect(() => {
    const index = active();
    if (index < 0) return;
    const move = (delta: number) =>
      active.set((index + delta + titles.length) % titles.length);
    return keymap.bind(
      { left: () => move(-1), right: () => move(1) },
      { when: "notEditing" },
    );
  });
  return (
    <View class="gap-3 w-full max-w-96">
      <Toolbar
        accessibilityLabel="Application menu"
        class="flex-row items-center gap-2"
      >
        {titles.map((title, index) => (
          <Menu
            open={active() === index}
            onOpenChange={({ open }) => {
              if (open) active.set(index);
              else if (active() === index) active.set(-1);
            }}
            trigger={
              <Button variant="ghost">
                <Text>{title}</Text>
              </Button>
            }
            popupClass="bg-popover border border-border rounded-lg p-1 min-w-48"
          >
            {index === 0 &&
              ["New Tab", "New Window", "Print"].map((label) => (
                <MenuItem onSelect={() => status.set(label)}>
                  <Text>{label}</Text>
                </MenuItem>
              ))}
            {index === 1 &&
              ["Undo", "Redo", "Cut", "Copy", "Paste"].map((label) => (
                <MenuItem onSelect={() => status.set(label)}>
                  <Text>{label}</Text>
                </MenuItem>
              ))}
            {index === 2 && (
              <>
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
              </>
            )}
            {index === 3 &&
              ["Pedro Duarte", "Colm Tuite"].map((name) => (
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
      </Toolbar>
      <Text class="text-sm text-muted-foreground">{status()}</Text>
    </View>
  );
}
