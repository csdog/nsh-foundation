import { View, Text, signal } from "nsh";
import { Input, Tab, Tabs } from "nsh/base";

export function Example() {
  const active = signal("Account");
  return (
    <View class="gap-3 w-full max-w-96">
      <Tabs class="bg-muted rounded-lg p-1">
        {["Account", "Password"].map((tab) => (
          <Tab
            selected={active() === tab}
            onPress={() => active.set(tab)}
            disabled={tab === "Password"}
            class="p-2"
          >
            <Text>{tab}</Text>
          </Tab>
        ))}
      </Tabs>
      <View class="gap-3 rounded-xl border border-border p-4 bg-card">
        <Text class="font-medium">{active()}</Text>
        {active() === "Account" ? (
          <Input
            class="border border-border rounded-md px-3 py-2"
            placeholder="Email address"
            keyboardType="email-address"
          />
        ) : (
          <Input masked placeholder="Password" />
        )}
      </View>
    </View>
  );
}
