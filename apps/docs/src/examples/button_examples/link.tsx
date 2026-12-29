import { View, Text } from "nsh";
import { openUrl } from "nsh";
import { Button } from "nsh-foundation/native";

export function Example() {
  return (
    <View class="gap-3 w-full max-w-96">
      <Button
        variant="link"
        onPress={() => {
          void openUrl("https://nsh.dev/");
        }}
      >
        <Text>Visit</Text>
      </Button>
    </View>
  );
}
