import { View, Text, signal } from "nsh";
import { Questionnaire } from "nsh-foundation/native";
export function Example() {
  const result = signal("");
  return (
    <View class="gap-3 w-full max-w-md">
      <Questionnaire
        submitLabel="Submit brief"
        items={[
          {
            name: "task",
            title: "What kind of change is this?",
            choices: [
              { value: "feature", label: "New feature" },
              { value: "fix", label: "Bug fix" },
              { value: "refactor", label: "Refactor" },
            ],
            description: "Choose the category that best describes the work.",
          },
          {
            name: "constraints",
            title: "Are there any implementation constraints?",
            choices: [
              { value: "no-dependencies", label: "Do not add dependencies" },
              { value: "no-migrations", label: "Do not change the database" },
              { value: "preserve-api", label: "Preserve the public API" },
            ],
            description:
              "Answer if needed, or intentionally skip this question.",
            optional: true,
            multiple: true,
            inputLabel: "Another implementation constraint",
            placeholder: "Describe another constraint…",
          },
          {
            name: "review",
            title: "How should the work be reviewed?",
            choices: [
              { value: "tests", label: "Run the test suite" },
              { value: "diff", label: "Review the final diff" },
              { value: "both", label: "Tests and diff review" },
            ],
            description:
              "Choose the checks the agent should complete before handoff.",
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
