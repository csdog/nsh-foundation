import { View, Text, signal } from "nsh";
import { Questionnaire } from "nsh-foundation/native";
export function Example() {
  const result = signal("");
  return (
    <View class="gap-3 w-full max-w-md">
      <Questionnaire
        submitLabel="Save execution plan"
        items={[
          {
            name: "runtime",
            title: "Where should the agent run?",
            choices: [
              { value: "local", label: "Local workspace" },
              { value: "cloud", label: "Cloud environment" },
            ],
            description: "Cloud runs add an environment question to this flow.",
          },
          {
            name: "environment",
            title: "Which cloud environment should it use?",
            choices: [
              { value: "preview", label: "Preview" },
              { value: "staging", label: "Staging" },
              { value: "isolated", label: "Isolated sandbox" },
            ],
            enabledWhen: { name: "runtime", value: "cloud" },
          },
          {
            name: "approval",
            title: "When should the agent request approval?",
            choices: [
              { value: "writes", label: "Before writing files" },
              { value: "commands", label: "Before running commands" },
              { value: "sensitive", label: "Only for sensitive actions" },
            ],
          },
        ]}
        onSubmit={({ answers }) => {
          result.set(
            "Submitted: " +
              answers
                .map((a) => a.name + ": " + a.values.join(", "))
                .join(" · "),
          );
        }}
      />
      <Text>{result()}</Text>
    </View>
  );
}
