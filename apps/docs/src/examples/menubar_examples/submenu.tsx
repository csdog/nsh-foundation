import { View, Text, signal, effect, keymap } from "nsh";
import { Button } from "nsh-foundation/native";
import { Toolbar, Menu, MenuItem, MenuSeparator, Submenu } from "nsh/base";

export function Example() {
  const status = signal("");
  const titles = ["File", "Edit", "View"];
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
            <MenuItem
              class="flex-row items-center gap-4 py-2 px-3 rounded-md hover:bg-accent"
              onSelect={() => status.set("Copy")}
            >
              <Text>Copy</Text>
              <Text class="text-xs text-muted-foreground">⌘C</Text>
            </MenuItem>
            <MenuItem
              class="flex-row items-center gap-4 py-2 px-3 rounded-md hover:bg-accent"
              onSelect={() => status.set("Cut")}
            >
              <Text>Cut</Text>
              <Text class="text-xs text-muted-foreground">⌘X</Text>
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
          </Menu>
        ))}
      </Toolbar>
      <Text class="text-sm text-muted-foreground">{status()}</Text>
    </View>
  );
}
