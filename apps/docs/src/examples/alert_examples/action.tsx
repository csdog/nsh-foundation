import { View, Text, signal } from "nsh";
import { Button, Alert } from "nsh-foundation/native";

export function Example() {
  const retry = signal(false);
  return (
    <View class="gap-3 w-full max-w-96">
      <Alert
        title="Unable to save"
        action={
          <Button onPress={() => retry.set(true)}>
            <Text>Retry</Text>
          </Button>
        }
      >
        <Text>{retry() ? "Retrying…" : "Connection lost."}</Text>
      </Alert>
    </View>
  );
}
