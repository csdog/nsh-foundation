import { Text, View, signal } from "nsh";
import { Button, MessageScroller } from "nsh-foundation/native";

const messages = [
  {
    id: "activation",
    body: "We're seeing activation dip after workspace creation. Can you help me find the likely step?",
    outgoing: true,
  },
  {
    id: "activation-reply",
    body: "The sharpest drop is between creating the workspace and inviting the first teammate.\n\nWorkspace creation is still healthy, but the invite step is where users pause. That gives us a specific point to investigate.",
    outgoing: false,
  },
  {
    id: "compare",
    body: "What should I compare before we change the onboarding flow?",
    outgoing: true,
  },
  {
    id: "compare-reply",
    body: "Compare three cohorts:\n\n1. Users who choose a template before inviting teammates.\n2. Users who start from a blank workspace.\n3. Users who skip invites and return within 24 hours.\n\nIf template users invite faster, test better first-run guidance.",
    outgoing: false,
  },
  {
    id: "experiment",
    body: "Can you turn that into an experiment?",
    outgoing: true,
  },
  {
    id: "experiment-reply",
    body: "Create a short checklist after workspace creation. Pick a template and add one project detail. Invite a teammate when the workspace has context.\n\nMeasure first invite completion, 24-hour return rate, and whether teams create a second project.",
    outgoing: false,
  },
  {
    id: "risk",
    body: "What's the risk if we delay the invite prompt?",
    outgoing: true,
  },
  {
    id: "risk-reply",
    body: "The main risk is reducing team creation for accounts that already know who they want to invite.\n\nKeep the invite action visible in the header and change the primary empty-state guidance. Confident teams get a direct route without forcing uncertain users through the invite step too early.\n\nCompare both activation and early retention before shipping the experiment more widely. Review the results with the onboarding team.\n\nBefore launch, pick a conversion window for each cohort and keep it fixed. Summarize the affected steps by account size, template use, and whether the workspace has a teammate. Keep the comparison readable for the people reviewing the rollout.\n\nAfter a week, read the qualitative feedback alongside the metric. Check whether someone who skipped the prompt found a different path to invite a teammate or simply abandoned the setup flow.",
    outgoing: false,
  },
];

export function Example() {
  const target = signal<string | null>(null);
  const request = signal(0);
  function jump(id: string) {
    target.set(id);
    request.set(request() + 1);
  }
  return (
    <View class="w-full max-w-96 rounded-xl border border-border">
      <Text class="p-3 font-semibold">Commands</Text>
      <MessageScroller
        messages={messages}
        target={target()}
        request={request()}
      />
      <View class="flex-row flex-wrap p-2 gap-2">
        {[
          ["start", "Go to start"],
          ["end", "Go to end"],
          ["activation", "Activation"],
          ["compare", "Compare"],
          ["experiment", "Experiment"],
          ["risk", "Risk"],
        ].map(([id, label]) => (
          <Button variant="outline" onPress={() => jump(id)}>
            <Text>{label}</Text>
          </Button>
        ))}
      </View>
    </View>
  );
}
