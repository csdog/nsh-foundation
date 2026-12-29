import { View, Text, signal } from "nsh";
import { Questionnaire } from "nsh-foundation/native";
export function Example() {
  const result = signal("");
  return (
    <View class="gap-3 w-full max-w-md">
      <Questionnaire
        submitLabel="Save approach"
        items={[
          {
            name: "approach",
            title: "How should the agent approach this refactor?",
            choices: [
              { value: "incremental", label: "Make the smallest safe change" },
              { value: "module", label: "Refactor one module at a time" },
              {
                value: "rewrite",
                label: "Replace the implementation completely",
              },
            ],
            description:
              "Choose a strategy or write a more specific instruction.",
            inputLabel: "Another refactoring approach",
            placeholder: "Describe another approach…",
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
