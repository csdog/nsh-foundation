import { View, Text, signal } from "nsh";
import { Questionnaire } from "nsh-foundation/native";
import { Progress } from "nsh/base";
export function Example() {
  const result = signal("");
  const step = signal(0);
  return (
    <View class="gap-3 w-full max-w-md">
      <Text>Checkpoint {step() + 1} of 4</Text>
      <Progress
        value={(step() + 1) * 25}
        trackClass="h-2 bg-muted rounded-full"
        indicatorClass="h-full bg-primary rounded-full"
      />
      <Questionnaire
        activeIndex={step()}
        onNavigate={({ index }) => step.set(index)}
        submitLabel="Save plan"
        items={[
          {
            name: "scope",
            title: "How large is the change?",
            choices: [
              { value: "small", label: "Small patch" },
              { value: "medium", label: "Feature-sized change" },
              { value: "large", label: "Cross-package change" },
            ],
          },
          {
            name: "strategy",
            title: "How should commits be organized?",
            choices: [
              { value: "single", label: "Single commit" },
              { value: "logical", label: "Logical commits" },
              { value: "squash", label: "Squash before review" },
            ],
          },
          {
            name: "tests",
            title: "Which tests should run?",
            choices: [
              { value: "targeted", label: "Targeted tests" },
              { value: "package", label: "Package suite" },
              { value: "workspace", label: "Full workspace" },
            ],
          },
          {
            name: "delivery",
            title: "How should the work be delivered?",
            choices: [
              { value: "patch", label: "Patch only" },
              { value: "commit", label: "Committed locally" },
              { value: "branch", label: "Push a review branch" },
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
