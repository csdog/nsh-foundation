import { View, Text, signal } from "nsh";
import { Link } from "nsh/base";
import { Icon } from "nsh-icon";
import { BadgeCheck, ChevronRight } from "nsh-icon-lucide";
import { Button, Item } from "nsh-foundation/native";

export function Example() {
  const selected = signal(false);
  return (
    <View class="w-full max-w-md gap-6">
      <Item
        variant="outline"
        title="Basic Item"
        description="A simple item with title and description."
        actions={
          <Button
            variant="outline"
            size="small"
            onPress={() => selected.set(true)}
          >
            <Text>Action</Text>
          </Button>
        }
      />
      <Link
        href="https://ui.shadcn.com/docs/components/base/item"
        class="w-full"
      >
        <Item
          variant="outline"
          size="small"
          title="Your profile has been verified."
          media={<Icon icon={BadgeCheck} size={20} />}
          actions={<Icon icon={ChevronRight} />}
        />
      </Link>
      {selected() && (
        <Text class="text-sm text-muted-foreground">
          Action selected in preview.
        </Text>
      )}
    </View>
  );
}
