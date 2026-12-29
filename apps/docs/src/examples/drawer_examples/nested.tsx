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
        <DrawerContent accessibilityLabel="Parent drawer">
          <View class="p-4 gap-3">
            <Text class="font-semibold">Parent drawer</Text>
            <DrawerRoot>
              <DrawerTrigger>
                <Text>Open child drawer</Text>
              </DrawerTrigger>
              <DrawerContent accessibilityLabel="Parent drawer">
                <View class="p-4 gap-3">
                  <Text class="font-semibold">Parent drawer</Text>
                  <Text>Close to return to the parent.</Text>
                  <DrawerClose>
                    <Text class="text-primary-foreground">Close</Text>
                  </DrawerClose>
                </View>
              </DrawerContent>
            </DrawerRoot>
            <DrawerClose>
              <Text class="text-primary-foreground">Close</Text>
            </DrawerClose>
          </View>
        </DrawerContent>
      </DrawerRoot>
    </View>
  );
}
