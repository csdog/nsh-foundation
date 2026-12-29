import { View, Text, signal } from "nsh";
import { Questionnaire } from "nsh-foundation/native";
export function Example() {
  const result = signal("");
  return (
    <View class="gap-3 w-full max-w-md">
      <Questionnaire
        reset
        hideSkip
        initialItem="verification"
        submitLabel="Update draft"
        items={[
          {
            name: "change",
            title: "What kind of migration is this?",
            choices: [
              { value: "incremental", label: "Incremental migration" },
              { value: "cutover", label: "Single cutover" },
            ],
            description: "This answer was saved during the previous session.",
            initial: ["incremental"],
          },
          {
            name: "verification",
            title: "How should the migration be verified?",
            choices: [
              { value: "tests", label: "Run migration tests" },
              { value: "typecheck", label: "Run the typecheck" },
              { value: "manual", label: "Perform a manual smoke test" },
            ],
            description:
              "These checks were selected during the previous session.",
            multiple: true,
            initial: ["tests", "typecheck"],
          },
          {
            name: "notes",
            title: "Anything else the agent should remember?",
            choices: [],
            description: "This note was saved with the draft.",
            optional: true,
            inputLabel: "Saved migration note",
            placeholder: "",
            initial: ["Keep the existing public API stable."],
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
