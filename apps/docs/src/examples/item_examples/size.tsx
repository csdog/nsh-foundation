import { View } from "nsh";
import { Icon } from "nsh-icon";
import { Inbox } from "nsh-icon-lucide";
import { Item } from "nsh-foundation/native";

export function Example() {
  return (
    <View class="w-full max-w-md gap-6">
      <Item
        variant="outline"
        mediaVariant="icon"
        media={<Icon icon={Inbox} />}
        title="Default Size"
        description="The standard size for most use cases."
      />
      <Item
        variant="outline"
        size="small"
        mediaVariant="icon"
        media={<Icon icon={Inbox} />}
        title="Small Size"
        description="A compact size for dense layouts."
      />
      <Item
        variant="outline"
        size="extraSmall"
        mediaVariant="icon"
        media={<Icon icon={Inbox} />}
        title="Extra Small Size"
        description="The most compact size available."
      />
    </View>
  );
}
