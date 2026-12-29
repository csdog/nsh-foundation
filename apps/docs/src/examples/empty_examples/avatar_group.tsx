import { View, Text, signal } from "nsh";
import { Button, Avatar } from "nsh-foundation/native";

export function Example() {
  const done = signal(false);
  return (
    <View class="gap-3 w-full max-w-96">
      <View class="rounded-xl p-3 gap-2 items-center justify-center">
        <View class="flex-row items-center gap-2">
          <Avatar
            name="Sofia"
            src="asset:/@docs/avatar-shadcn.jpg"
            fallback="SF"
          />
          <Avatar
            name="Sofia"
            src="asset:/@docs/avatar-shadcn.jpg"
            fallback="SF"
          />
          <Avatar
            name="Sofia"
            src="asset:/@docs/avatar-shadcn.jpg"
            fallback="SF"
          />
          <Text class="font-medium">No projects yet</Text>
        </View>
        <Button onPress={() => done.set(true)}>
          <Text>{done() ? "Done" : "Create project"}</Text>
        </Button>
      </View>
    </View>
  );
}
