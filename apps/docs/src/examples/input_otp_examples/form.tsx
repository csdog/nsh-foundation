import { View, Text, signal } from "nsh";
import { Button, InputOtp } from "nsh-foundation/native";

export function Example() {
  const code = signal("");
  const submitted = signal(false);
  const invalid = () => submitted() && code() !== "123456";
  function edit(value: string) {
    submitted.set(false);
    code.set(value);
  }
  return (
    <View class="gap-3 w-full max-w-96">
      <InputOtp
        accessibilityLabel="Verification code"
        length={6}
        groupSize={3}
        value={code()}
        invalid={invalid()}
        onChange={({ value }) => edit(value)}
      />
      <Text class={invalid() ? "text-destructive" : "text-muted-foreground"}>
        {invalid()
          ? "Invalid code. Try 123456."
          : submitted()
            ? "Sample code verified."
            : "Enter the sample code 123456."}
      </Text>
      <Button disabled={code().length !== 6} onPress={() => submitted.set(true)}>
        <Text>Verify</Text>
      </Button>
      <Button onPress={() => edit("")}>
        <Text>Resend code</Text>
      </Button>
    </View>
  );
}
