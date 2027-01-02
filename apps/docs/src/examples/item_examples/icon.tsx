import { View, Text, signal } from "nsh";
import { Icon } from "nsh-icon";
import { ShieldAlert } from "nsh-icon-lucide";
import { Button, Item } from "nsh-foundation/native";

export function Example() {
  const reviewed = signal(false);
  return (
    <View class="w-full max-w-md gap-2">
      <Item
        variant="outline"
        mediaVariant="icon"
        media={<Icon icon={ShieldAlert} />}
        title="Security Alert"
        description="New login detected from unknown device."
        actions={
          <Button
            variant="outline"
            size="small"
            onPress={() => reviewed.set(true)}
          >
            <Text>Review</Text>
          </Button>
        }
      />
      {reviewed() && (
        <Text class="text-sm text-muted-foreground">
          Review selected in preview.
        </Text>
      )}
    </View>
  );
}
