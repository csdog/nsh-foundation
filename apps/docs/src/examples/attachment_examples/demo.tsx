import { View, Scroll } from "nsh";
import { Attachment } from "nsh-foundation/native";
export function Example() {
  return (
    <Scroll horizontal class="w-full">
      <View class="flex-row gap-2">
        {["workspace", "desk", "office"].map((name) => (
          <View class="w-32">
            <Attachment
              title={name + ".png"}
              description="PNG"
              src={"asset:/@docs/attachment-" + name + ".jpg"}
            />
          </View>
        ))}
      </View>
    </Scroll>
  );
}
