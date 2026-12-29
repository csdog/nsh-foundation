import { View, Image } from "nsh";
import { AspectRatio } from "nsh-foundation/native";

export function Example() {
  return (
    <View style={{ direction: "rtl" }} class="gap-3 w-full max-w-96">
      <AspectRatio ratio={16 / 9}>
        <Image
          src="asset:/@docs/avatar-shadcn.jpg"
          class="w-full h-full rounded-lg"
        />
      </AspectRatio>
    </View>
  );
}
