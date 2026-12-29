import { View, Text, signal } from "nsh";
import { Button } from "nsh-foundation/native";
import { Menu, MenuItem } from "nsh/base";

export function Example() {
  const status = signal("");
  return (
    <View style={{ direction: "rtl" }} class="gap-3 w-full max-w-96">
      <View class="flex-row items-center gap-2">
        {["Getting Started", "Components", "Docs"].map((title) => (
          <Menu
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
      </View>
      <Text class="text-sm text-muted-foreground">{status()}</Text>
    </View>
  );
}
