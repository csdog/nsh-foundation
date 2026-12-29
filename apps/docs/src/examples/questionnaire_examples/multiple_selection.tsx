import { View, Text, signal } from "nsh";
import { Questionnaire } from "nsh-foundation/native";
export function Example() {
  const result = signal("");
  return (
    <View class="gap-3 w-full max-w-md">
      <Questionnaire
        submitLabel="Confirm context"
        items={[
          {
            name: "context",
            title: "What context should the agent inspect?",
            choices: [
              { value: "source", label: "Relevant source files" },
              { value: "tests", label: "Existing tests" },
              { value: "docs", label: "Architecture documentation" },
              { value: "history", label: "Recent commit history" },
            ],
            description:
              "Select every source that may affect the implementation.",
            multiple: true,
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
