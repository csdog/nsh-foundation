import { View, Text, signal } from "nsh";
import { Questionnaire, Button } from "nsh-foundation/native";
import { Dialog } from "nsh/base";
export function Example() {
  const result = signal("");
  const open = signal(false);
  return (
    <View class="gap-3 w-full max-w-md">
      <Button onPress={() => open.set(true)}>
        <Text>Start</Text>
      </Button>
      <Dialog open={open()} onCancel={() => open.set(false)}>
        <View class="bg-card p-4 rounded-xl gap-3">
          <Questionnaire
            submitLabel="Save plan"
            items={[
              {
                name: "scope",
                title: "Which files are in scope?",
                choices: [
                  { value: "component", label: "Component only" },
                  { value: "feature", label: "Complete feature directory" },
                  { value: "workspace", label: "Any related workspace file" },
                ],
                description:
                  "Choose how broadly the agent can update the workspace.",
              },
              {
                name: "tests",
                title: "How much verification is needed?",
                choices: [
                  { value: "targeted", label: "Targeted tests" },
                  { value: "package", label: "Package tests" },
                  { value: "full", label: "Full workspace verification" },
                ],
                description:
                  "Choose the checks the agent should run before handoff.",
              },
            ]}
            onSubmit={({ answers }) => {
              result.set(
                "Submitted: " +
                  answers
                    .map((a) => a.name + ": " + a.values.join(", "))
                    .join(" · "),
              );
              open.set(false);
            }}
          />
          <Button variant="outline" onPress={() => open.set(false)}>
            <Text>Close</Text>
          </Button>
        </View>
      </Dialog>
      <Text>{result()}</Text>
    </View>
  );
}
