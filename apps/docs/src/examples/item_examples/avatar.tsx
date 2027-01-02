import { View, Text, signal, windowSize } from "nsh";
import { Icon } from "nsh-icon";
import { Plus } from "nsh-icon-lucide";
import { Avatar, AvatarGroup, Button, Item } from "nsh-foundation/native";

export function Example() {
  const status = signal("");
  return (
    <View class="w-full max-w-md gap-4">
      <Item
        variant="outline"
        title="Evil Rabbit"
        description="Last seen 5 months ago"
        media={
          <Avatar
            name="evilrabbit"
            size="large"
            src="asset:/@docs/avatar-evilrabbit.png"
            fallback="ER"
          />
        }
        actions={
          <Button
            variant="outline"
            size="iconSmall"
            class="rounded-full"
            accessibilityLabel="Invite Evil Rabbit"
            onPress={() => status.set("Invite selected · Evil Rabbit")}
          >
            <Icon icon={Plus} />
          </Button>
        }
      />
      <Item
        variant="outline"
        title="No Team Members"
        description="Invite your team to collaborate on this project."
        media={
          <AvatarGroup>
            {windowSize().width >= 640 && (
              <>
                <Avatar
                  name="shadcn"
                  src="asset:/@docs/avatar-shadcn.jpg"
                  fallback="CN"
                  grayscale
                />
                <Avatar
                  name="maxleiter"
                  src="asset:/@docs/avatar-maxleiter.png"
                  fallback="LR"
                  grayscale
                />
              </>
            )}
            <Avatar
              name="evilrabbit"
              src="asset:/@docs/avatar-evilrabbit.png"
              fallback="ER"
              grayscale
            />
          </AvatarGroup>
        }
        actions={
          <Button
            variant="outline"
            size="small"
            onPress={() => status.set("Invite team selected.")}
          >
            <Text>Invite</Text>
          </Button>
        }
      />
      {!!status() && (
        <Text class="text-muted-foreground text-sm">{status()}</Text>
      )}
    </View>
  );
}
