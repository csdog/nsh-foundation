import { View, Text } from "nsh";
import { Alert } from "nsh-foundation/native";

export function Example() {
  return (
    <View style={{ direction: "rtl" }} class="gap-3 w-full max-w-96">
      <Alert title="Heads up!">
        <Text>Your account settings have been updated.</Text>
      </Alert>
    </View>
  );
}
