import { View, Text } from "nsh";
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
          accessibilityLabel="Floating drawer"
          side="right"
          width={360}
          inset={16}
        >
          <View class="p-4 gap-3">
            <Text class="font-semibold">Floating drawer</Text>
            <DrawerClose>
              <Text class="text-primary-foreground">Close</Text>
            </DrawerClose>
          </View>
        </DrawerContent>
      </DrawerRoot>
    </View>
  );
}
