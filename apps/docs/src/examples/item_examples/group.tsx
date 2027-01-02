import { View, Text, signal } from "nsh";
import { Icon } from "nsh-icon";
import { Plus } from "nsh-icon-lucide";
import { Avatar, Button, Item } from "nsh-foundation/native";

export function Example() {
  const people = [
    { name: "shadcn", image: "avatar-shadcn.jpg", initials: "CN" },
    { name: "maxleiter", image: "avatar-maxleiter.png", initials: "LR" },
    { name: "evilrabbit", image: "avatar-evilrabbit.png", initials: "ER" },
  ];
  const invited = signal("");
  return (
    <View class="w-full max-w-md gap-4">
      {people.map(({ name, image, initials }) => (
        <Item
          variant="outline"
          title={name}
          description={name + "@vercel.com"}
          media={
            <Avatar
              name={name}
              src={"asset:/@docs/" + image}
              fallback={initials}
              grayscale
            />
          }
          actions={
            <Button
              variant="ghost"
              class="rounded-full"
              size="icon"
              accessibilityLabel={"Invite " + name}
              onPress={() => invited.set(name)}
            >
              <Icon icon={Plus} />
            </Button>
          }
        />
      ))}
      {!!invited() && (
        <Text class="text-muted-foreground text-sm">
          Invite selected · {invited()}
        </Text>
      )}
    </View>
  );
}
