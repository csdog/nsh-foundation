import { View, Text, signal } from "nsh";
import { Button } from "nsh-foundation/native";
import { Toast } from "nsh/base";

export function Example() {
  const message = signal("");
  return (
    <View class="gap-3 w-full max-w-96">
      <View class="flex-row items-center gap-2">
        <Button onPress={() => message.set("Saved")}>
          <Text>Saved</Text>
        </Button>
        <Button onPress={() => message.set("Failed")}>
          <Text>Failed</Text>
        </Button>
      </View>
      {message() && (
        <Toast onDismissRequest={() => message.set("")}>
          <View class="gap-3 rounded-xl border border-border p-4 bg-card">
            <Text>{message()}</Text>
            <Button onPress={() => message.set("")}>
              <Text>Dismiss</Text>
            </Button>
          </View>
        </Toast>
      )}
    </View>
  );
}
