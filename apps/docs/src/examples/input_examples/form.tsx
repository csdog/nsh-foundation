import { View, Text, signal } from "nsh";
import { Button } from "nsh-foundation/native";
import { Input, Select } from "nsh/base";

export function Example() {
  const name = signal("");
  const email = signal("");
  const phone = signal("");
  const address = signal("");
  const country = signal("us");
  const countries = [
    { value: "us", title: "United States" },
    { value: "uk", title: "United Kingdom" },
    { value: "ca", title: "Canada" },
  ];
  const submitted = signal(false);
  const missing = () => submitted() && !name().trim();
  const invalid = () =>
    submitted() &&
    !!email().trim() &&
    !/^[^@\s]+@[^@.\s]+(?:\.[^@.\s]+)+$/.test(email().trim());
  const submit = () => submitted.set(true);
  function reset() {
    submitted.set(false);
    for (const field of [name, email, phone, address]) field.set("");
    country.set("us");
  }
  const fieldClass = "border border-border rounded-md px-3 py-2";
  return (
    <View class="gap-3 w-full max-w-96">
      <Text>Name</Text>
      <Input
        accessibilityLabel="Name"
        placeholder="Evil Rabbit"
        class={fieldClass}
        accessibilityState={{ invalid: missing() }}
        value={name()}
        onChange={({ value }) => name.set(value)}
        onSubmit={submit}
      />
      {missing() && <Text class="text-destructive">Enter your name.</Text>}
      <Text>Email</Text>
      <Input
        accessibilityLabel="Email"
        placeholder="john@example.com"
        keyboardType="email-address"
        class={fieldClass}
        accessibilityState={{ invalid: invalid() }}
        value={email()}
        onChange={({ value }) => email.set(value)}
        onSubmit={submit}
      />
      {invalid() && (
        <Text class="text-destructive">Enter a valid email address.</Text>
      )}
      <Input
        accessibilityLabel="Phone"
        placeholder="Phone"
        class={fieldClass}
        value={phone()}
        onChange={({ value }) => phone.set(value)}
        onSubmit={submit}
      />
      <Input
        accessibilityLabel="Address"
        placeholder="Address"
        class={fieldClass}
        value={address()}
        onChange={({ value }) => address.set(value)}
        onSubmit={submit}
      />
      <Select
        accessibilityLabel="Country"
        items={countries}
        value={country()}
        trigger={
          <View class={fieldClass}>
            <Text>{countries.find((c) => c.value === country())?.title}</Text>
          </View>
        }
        popupClass="bg-popover border border-border p-1 rounded-md"
        itemClass="p-2 hover:bg-accent"
        onChange={({ value }) => country.set(value ?? "us")}
      />
      <View class="flex-row gap-2">
        <Button variant="outline" onPress={reset}>
          <Text>Cancel</Text>
        </Button>
        <Button onPress={submit}>
          <Text>Submit</Text>
        </Button>
      </View>
      {submitted() && !missing() && !invalid() && (
        <Text>Sample form validated.</Text>
      )}
    </View>
  );
}
