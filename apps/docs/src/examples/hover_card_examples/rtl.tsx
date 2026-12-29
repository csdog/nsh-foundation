import { View, Text } from "nsh";
import { Button, Avatar } from "nsh-foundation/native";
import { HoverCard } from "nsh/base";

export function Example() {
  return (
    <View style={{ direction: "rtl" }} class="gap-3 w-full max-w-96">
      <HoverCard
        placement="bottom"
        trigger={
          <Button variant="outline">
            <Text>Hover me</Text>
          </Button>
        }
      >
        <View class="gap-3 rounded-xl border border-border p-4 bg-card">
          <Text class="font-semibold">Profile</Text>
          <Avatar
            name="Sofia"
            src="asset:/@docs/avatar-shadcn.jpg"
            fallback="SF"
          />
          <Text>Building Native Shell apps.</Text>
        </View>
      </HoverCard>
    </View>
  );
}
