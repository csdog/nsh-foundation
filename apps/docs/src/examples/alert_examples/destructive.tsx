import { View, Text } from "nsh";
import { Alert } from "nsh-foundation/native";

export function Example() {
  return (
    <View class="gap-3 w-full max-w-96">
      <Alert title="Unable to save" destructive>
        <Text>Check your connection.</Text>
      </Alert>
    </View>
  );
}
