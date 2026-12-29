import { View, Text, signal } from "nsh";
import { Questionnaire } from "nsh-foundation/native";
export function Example() {
  const result = signal("");
  return (
    <View class="gap-3 w-full max-w-md">
      <Questionnaire
        validation={{
          matches: [
            { name: "detail", value: "summary" },
            { name: "audience", value: "public" },
          ],
          item: "detail",
          message:
            "Public answers need enough context. Choose a complete answer.",
        }}
        submitLabel="Validate answers"
        items={[
          {
            name: "detail",
            title: "How much detail should the answer include?",
            choices: [
              { value: "summary", label: "Concise summary" },
              { value: "complete", label: "Complete answer" },
            ],
            description: "Choose the response depth.",
          },
          {
            name: "audience",
            title: "Who will read the answer?",
            choices: [
              { value: "team", label: "Internal team" },
              { value: "public", label: "Public audience" },
            ],
            description: "Public answers require complete context.",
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
