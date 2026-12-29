import { View } from "nsh";
import { Icon } from "nsh-icon";
import { Item } from "nsh-foundation/native";

export function Example() {
  return (
    <View class="w-full max-w-md gap-6">
      <Item
        mediaVariant="icon"
        media={<Icon icon="asset:/@docs/lucide/inbox.svg" />}
        title="Default Variant"
        description="Transparent background with no border."
      />
      <Item
        variant="outline"
        mediaVariant="icon"
        media={<Icon icon="asset:/@docs/lucide/inbox.svg" />}
        title="Outline Variant"
        description="Outlined style with a visible border."
      />
      <Item
        variant="muted"
        mediaVariant="icon"
        media={<Icon icon="asset:/@docs/lucide/inbox.svg" />}
        title="Muted Variant"
        description="Muted background for secondary content."
      />
    </View>
  );
}
