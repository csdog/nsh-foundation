import { View, Text, signal } from "nsh";
import { Menu, MenuItem } from "nsh/base";
import { Icon } from "nsh-icon";
import { ChevronDown } from "nsh-icon-lucide";
import { Avatar, Button, Item } from "nsh-foundation/native";

export function Example() {
  const people = [
    { name: "shadcn", image: "avatar-shadcn.jpg", initials: "CN" },
    { name: "maxleiter", image: "avatar-maxleiter.png", initials: "LR" },
    { name: "evilrabbit", image: "avatar-evilrabbit.png", initials: "ER" },
  ];
  const selected = signal("");
  return (
    <View class="gap-3 items-center">
      <Menu
        align="end"
        trigger={
          <Button variant="outline">
            <Text>Select</Text>
            <Icon icon={ChevronDown} />
          </Button>
        }
        popupClass="bg-popover border border-border rounded-lg p-1 w-56"
      >
        {people.map(({ name, image, initials }) => (
          <MenuItem
            class="w-full rounded-lg hover:bg-accent focus:bg-accent"
            accessibilityLabel={name}
            onSelect={() => selected.set(name)}
          >
            <Item
              size="extraSmall"
              title={name}
              description={name + "@vercel.com"}
              media={
                <Avatar
                  name={name}
                  size="small"
                  src={"asset:/@docs/" + image}
                  fallback={initials}
                  grayscale
                />
              }
            />
          </MenuItem>
        ))}
      </Menu>
      {!!selected() && (
        <Text class="text-muted-foreground text-sm">
          Selected · {selected()}
        </Text>
      )}
    </View>
  );
}
