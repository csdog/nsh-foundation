import { View, Text, windowSize } from "nsh";
import { Input } from "nsh/base";
import {
  DrawerRoot,
  DrawerTrigger,
  DrawerContent,
  DrawerClose,
} from "nsh-foundation/native";
export function Example() {
  return (
    <View class="gap-2">
      <DrawerRoot>
        <DrawerTrigger>
          <Text>Open drawer</Text>
        </DrawerTrigger>
        <DrawerContent
          accessibilityLabel="Edit profile"
          centered={windowSize().width >= 640}
        >
          <View class="p-4 gap-3">
            <Text class="font-semibold">Edit profile</Text>
            <Input placeholder="Email" />
            <DrawerClose>
              <Text class="text-primary-foreground">Close</Text>
            </DrawerClose>
          </View>
        </DrawerContent>
      </DrawerRoot>
    </View>
  );
}
