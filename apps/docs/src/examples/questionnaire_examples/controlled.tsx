import { View, Text, signal } from "nsh";
import { Questionnaire, Button } from "nsh-foundation/native";
export function Example() {
  const result = signal("");
  const step = signal(0);
  return (
    <View class="gap-3 w-full max-w-md">
      <Text>Checkpoint {step() + 1} of 3</Text>
      <Button variant="outline" onPress={() => step.set(0)}>
        <Text>Return to start</Text>
      </Button>
      <Questionnaire
        activeIndex={step()}
        onNavigate={({ index }) => step.set(index)}
        submitLabel="Save plan"
        items={[
          {
            name: "scope",
            title: "What may the agent change?",
            choices: [
              { value: "component", label: "Only the target component" },
              { value: "tests", label: "Component and related tests" },
              { value: "feature", label: "The complete feature area" },
            ],
            description:
              "The host stores the active checkpoint while Questionnaire navigates.",
          },
          {
            name: "checks",
            title: "Which verification level should it use?",
            choices: [
              { value: "targeted", label: "Targeted tests" },
              { value: "package", label: "Package tests and typecheck" },
              { value: "full", label: "Full workspace verification" },
            ],
          },
          {
            name: "output",
            title: "What should the agent return when finished?",
            choices: [
              { value: "summary", label: "Concise summary" },
              { value: "diff", label: "Summary with changed files" },
              { value: "handoff", label: "Detailed implementation handoff" },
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
