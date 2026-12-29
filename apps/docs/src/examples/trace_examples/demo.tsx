import { View, Text, signal, cleanup, openUrl } from "nsh";
import { Trace, TraceLine, Button } from "nsh-foundation/native";
const commands = [
  ["pnpm --version", "10.18.0"],
  [
    "git diff --stat HEAD~1 -- package.json pnpm-lock.yaml",
    "package.json | 2 +- 1 file changed",
  ],
  [
    "pnpm install --frozen-lockfile",
    "ERR_PNPM_OUTDATED_LOCKFILE: pnpm-lock.yaml is not up to date with package.json.",
  ],
];
export function Example() {
  const phase = signal(commands.length + 1);
  let timer: ReturnType<typeof setInterval> | undefined;
  function replay() {
    if (timer !== undefined) clearInterval(timer);
    phase.set(0);
    timer = setInterval(() => {
      phase.set(phase() + 1);
      if (phase() > commands.length) clearInterval(timer);
    }, 900);
  }
  cleanup(() => {
    if (timer !== undefined) clearInterval(timer);
  });
  return (
    <View class="w-full max-w-md gap-3">
      <Trace>
        <TraceLine
          collapsible
          title={phase() === 0 ? "Thinking…" : "Checked CI configuration"}
          status={phase() === 0 ? "running" : "default"}
        >
          <Text>
            Compare the package manifest with the lockfile before installing.
          </Text>
        </TraceLine>
        {commands.map(([name, output], i) =>
          phase() > i ? (
            <TraceLine
              collapsible
              title={
                (phase() === i + 1
                  ? "Running "
                  : i === 2
                    ? "Failed to run "
                    : "Ran ") + name
              }
              status={
                phase() === i + 1 ? "running" : i === 2 ? "error" : "default"
              }
            >
              <Text class="text-sm">
                {phase() === i + 1 ? "Running…" : output}
              </Text>
            </TraceLine>
          ) : null,
        )}
      </Trace>
      {phase() > commands.length ? (
        <Button
          variant="link"
          onPress={() => {
            void openUrl("https://pnpm.io/cli/install");
          }}
        >
          <Text>Source: pnpm install</Text>
        </Button>
      ) : null}
      <Button variant="outline" onPress={replay}>
        <Text>Replay</Text>
      </Button>
    </View>
  );
}
