import { View, Text, signal } from "nsh";
import { Questionnaire, Button } from "nsh-foundation/native";
export function Example() {
  const result = signal("");
  const mode = signal("Letters");
  return (
    <View class="gap-3 w-full max-w-md">
      <View class="flex-row gap-1">
        {["None", "Letters", "Numbers"].map((option) => (
          <Button
            variant={mode() === option ? "default" : "outline"}
            onPress={() => mode.set(option)}
          >
            <Text>{option}</Text>
          </Button>
        ))}
      </View>
      <Questionnaire
        letterShortcuts={mode() === "Letters"}
        numberShortcuts={mode() === "Numbers"}
        submitLabel="Confirm action"
        items={[
          {
            name: "action",
            title: "What should the agent do next?",
            choices: [
              { value: "inspect", label: "Inspect the implementation" },
              { value: "tests", label: "Run the relevant tests" },
              { value: "patch", label: "Prepare the patch" },
            ],
            description:
              "Use the displayed shortcut or navigate with the keyboard.",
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
