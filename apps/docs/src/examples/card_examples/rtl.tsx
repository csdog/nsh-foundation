import { View, Text, signal } from "nsh";
import { Button, Card } from "nsh-foundation/native";
import { Input } from "nsh/base";

export function Example() {
  const email = signal("");
  const sent = signal(false);
  return (
    <View style={{ direction: "rtl" }} class="gap-3 w-full max-w-96">
      <Card
        title="Login to your account"
        description="Enter your email to continue."
      >
        <View class="gap-3 w-full max-w-96">
          <Input
            placeholder="Email"
            value={email()}
            onChange={({ value }) => email.set(value)}
          />
          <Button disabled={!email()} onPress={() => sent.set(true)}>
            <Text>Continue</Text>
          </Button>
          <Text>{sent() ? "Check your inbox" : ""}</Text>
        </View>
      </Card>
    </View>
  );
}
