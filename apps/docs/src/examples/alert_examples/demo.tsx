import { View, Text } from "nsh";
import { Alert } from "nsh-foundation/native";

export function Example() {
  return (
    <View class="gap-3 w-full max-w-96">
      <Alert class="bg-muted" title="Success">
        <Text>Your account settings have been updated.</Text>
      </Alert>
    </View>
  );
}
