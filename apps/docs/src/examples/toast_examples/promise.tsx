import { View, Text, signal } from "nsh";
import { Button } from "nsh-foundation/native";
import { Toast } from "nsh/base";

export function Example() {
  const message = signal("");
  return (
    <View class="gap-3 w-full max-w-96">
      <Button
        onPress={() => {
          message.set("Saving…");
          setTimeout(() => message.set("Saved"), 800);
        }}
      >
        <Text>Save</Text>
      </Button>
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
