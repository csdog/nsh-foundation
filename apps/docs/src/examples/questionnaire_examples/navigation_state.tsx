import { View, Text, signal } from "nsh";
import { Questionnaire } from "nsh-foundation/native";
export function Example() {
  const result = signal("");
  return (
    <View class="gap-3 w-full max-w-md">
      <Questionnaire
        requireAnswer
        submitLabel="Save permissions"
        items={[
          {
            name: "permission",
            title: "What may the agent modify?",
            choices: [
              { value: "files", label: "Project files" },
              { value: "tests", label: "Project files and tests" },
              { value: "config", label: "Files, tests, and configuration" },
            ],
            description:
              "Next is intentionally disabled until an answer is selected.",
          },
          {
            name: "verification",
            title: "What must pass before completion?",
            choices: [
              { value: "tests", label: "Tests" },
              { value: "types", label: "Tests and types" },
              { value: "all", label: "Tests, types, and visual QA" },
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
