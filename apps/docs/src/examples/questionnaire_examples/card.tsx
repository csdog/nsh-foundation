import { View, Text, signal } from "nsh";
import { Questionnaire } from "nsh-foundation/native";
export function Example() {
  const result = signal("");
  return (
    <View class="gap-3 w-full max-w-md">
      <View class="rounded-xl bg-card border border-border p-4">
        <Questionnaire
          submitLabel="Save plan"
          items={[
            {
              name: "task",
              title: "What should the agent work on?",
              choices: [
                { value: "fix", label: "Fix the failing tests" },
                { value: "refactor", label: "Refactor the data layer" },
                { value: "docs", label: "Update the integration guide" },
              ],
              description: "Choose the task that should be handled next.",
            },
            {
              name: "output",
              title: "What should the final handoff include?",
              choices: [
                { value: "summary", label: "Summary only" },
                { value: "files", label: "Summary and changed files" },
                { value: "review", label: "Full review handoff" },
              ],
              description: "Pick the level of detail needed for review.",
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
      </View>
      <Text>{result()}</Text>
    </View>
  );
}
