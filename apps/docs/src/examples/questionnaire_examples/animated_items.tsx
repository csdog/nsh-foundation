import { View, Text, signal } from "nsh";
import { Questionnaire } from "nsh-foundation/native";
export function Example() {
  const result = signal("");
  return (
    <View class="gap-3 w-full max-w-md">
      <Questionnaire
        animated
        submitLabel="Save plan"
        items={[
          {
            name: "task",
            title: "What should the agent do?",
            choices: [
              { value: "implement", label: "Implement the requested change" },
              { value: "debug", label: "Debug the current behavior" },
              { value: "review", label: "Review the implementation" },
            ],
            description: "Choose the task for this run.",
          },
          {
            name: "review",
            title: "How should the work be reviewed?",
            choices: [
              { value: "targeted", label: "Targeted checks" },
              { value: "complete", label: "Complete test suite" },
              { value: "manual", label: "Tests and manual QA" },
            ],
            description: "Select the verification depth.",
          },
          {
            name: "delivery",
            title: "How should the result be delivered?",
            choices: [
              { value: "summary", label: "Concise summary" },
              { value: "diff", label: "Summary and changed files" },
              { value: "handoff", label: "Detailed review handoff" },
            ],
            description: "Choose the final handoff format.",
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
