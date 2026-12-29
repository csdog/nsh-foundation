import { View, Text, signal, effect, keymap } from "nsh";
import { Button } from "nsh-foundation/native";
import { Toolbar, Menu, MenuItem } from "nsh/base";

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
      { left: () => move(1), right: () => move(-1) },
      { when: "notEditing" },
    );
  });
  return (
    <View style={{ direction: "rtl" }} class="gap-3 w-full max-w-96">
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
              onSelect={() => status.set("رجوع")}
            >
              <Text>رجوع</Text>
            </MenuItem>
            <MenuItem
              class="flex-row items-center gap-4 py-2 px-3 rounded-md hover:bg-accent"
              onSelect={() => status.set("إلى الأمام")}
            >
              <Text>إلى الأمام</Text>
            </MenuItem>
            <MenuItem
              class="flex-row items-center gap-4 py-2 px-3 rounded-md hover:bg-accent"
              onSelect={() => status.set("تحديث")}
            >
              <Text>تحديث</Text>
            </MenuItem>
          </Menu>
        ))}
      </Toolbar>
      <Text class="text-sm text-muted-foreground">{status()}</Text>
    </View>
  );
}
