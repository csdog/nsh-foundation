import { View, Text, signal } from "nsh";
import { Checkbox, Table, TableBody, TableRow, TableCell } from "nsh/base";

export function Example() {
  const options = ["Project", "Team"];
  const selected = signal<string[]>([]);
  function change(name: string, checked: boolean) {
    selected.set(
      checked
        ? [...selected(), name]
        : selected().filter((item) => item !== name),
    );
  }
  return (
    <View class="gap-3 w-full max-w-96">
      <View class="flex-row items-center gap-2">
        <Checkbox
          class="flex-row items-center gap-2 disabled:opacity-50"
          indicatorClass="size-4 rounded border border-input items-center justify-center checked:bg-primary indeterminate:bg-primary"
          indicator={
            <View>
              <Text class="text-xs text-primary-foreground">
                {selected().length === options.length
                  ? "✓"
                  : selected().length
                    ? "−"
                    : ""}
              </Text>
            </View>
          }
          accessibilityLabel="Select all"
          checked={selected().length === options.length}
          indeterminate={
            selected().length > 0 && selected().length < options.length
          }
          onChange={({ checked: value }) => selected.set(value ? options : [])}
        >
          <Text class="text-sm font-medium">Select all</Text>
        </Checkbox>
      </View>
      <Table>
        <TableBody>
          {options.map((name) => (
            <TableRow>
              <TableCell>
                <Checkbox
                  class="flex-row items-center gap-2 disabled:opacity-50"
                  indicatorClass="size-4 rounded border border-input items-center justify-center checked:bg-primary indeterminate:bg-primary"
                  indicator={
                    <View>
                      <Text class="text-xs text-primary-foreground">
                        {selected().includes(name) ? "✓" : ""}
                      </Text>
                    </View>
                  }
                  checked={selected().includes(name)}
                  onChange={({ checked: value }) => change(name, value)}
                >
                  <Text>{name}</Text>
                </Checkbox>
              </TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </View>
  );
}
