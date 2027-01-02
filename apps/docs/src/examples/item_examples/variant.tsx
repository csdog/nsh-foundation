import { View } from "nsh";
import { Icon } from "nsh-icon";
import { Inbox } from "nsh-icon-lucide";
import { Item } from "nsh-foundation/native";

export function Example() {
  return (
    <View class="w-full max-w-md gap-6">
      <Item
        mediaVariant="icon"
        media={<Icon icon={Inbox} />}
        title="Default Variant"
        description="Transparent background with no border."
      />
      <Item
        variant="outline"
        mediaVariant="icon"
        media={<Icon icon={Inbox} />}
        title="Outline Variant"
        description="Outlined style with a visible border."
      />
      <Item
        variant="muted"
        mediaVariant="icon"
        media={<Icon icon={Inbox} />}
        title="Muted Variant"
        description="Muted background for secondary content."
      />
    </View>
  );
}
