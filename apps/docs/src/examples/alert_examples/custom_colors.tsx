import { View, Text } from "nsh";
import { Alert } from "nsh-foundation/native";

export function Example() {
  return (
    <View class="gap-3 w-full max-w-96">
      <Alert title="Heads up!" class="bg-blue-50 border-blue-500">
        <Text>Your account settings have been updated.</Text>
      </Alert>
    </View>
  );
}
