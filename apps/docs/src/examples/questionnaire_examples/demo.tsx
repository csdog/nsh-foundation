import { Text, View, signal } from "nsh";
import { Questionnaire } from "nsh-foundation/native";

export function Example() {
  const response = signal("");
  return (
    <View class="gap-4 w-full max-w-md">
      <Questionnaire
        letterShortcuts
        submitLabel="Save plan"
        items={[
          {
            name: "direction",
            title: "What should the agent build next?",
            description: "Choose a direction or describe another task.",
            choices: [
              {
                value: "tool-calls",
                label: "Tool call timeline",
                description: "Show what the agent ran and what came back.",
              },
              {
                value: "approvals",
                label: "Approval checkpoints",
                description: "Ask before sensitive or destructive actions.",
              },
              {
                value: "handoffs",
                label: "Sub-agent handoffs",
                description:
                  "Make delegated work and results easier to follow.",
              },
            ],
            inputLabel: "Another agent feature",
            placeholder: "Describe another feature…",
          },
          {
            name: "signals",
            title: "What should every progress update include?",
            description: "Select all that apply, or skip this question.",
            optional: true,
            multiple: true,
            choices: [
              { value: "progress", label: "Progress" },
              { value: "decisions", label: "Decisions" },
              { value: "risks", label: "Risks" },
              { value: "next-step", label: "Next step" },
            ],
          },
          {
            name: "timing",
            title: "When should work begin?",
            description: "Choose when the agent should begin the work.",
            choices: [
              { value: "now", label: "Start now" },
              { value: "next-cycle", label: "Next development cycle" },
              { value: "backlog", label: "Add it to the backlog" },
            ],
          },
        ]}
        onSubmit={({ answers }) =>
          response.set(
            "Agent brief submitted. " +
              answers
                .map(({ name, values }) => name + ": " + values.join(", "))
                .join(" · "),
          )
        }
      />
      <Text class="text-muted-foreground">{response()}</Text>
    </View>
  );
}
