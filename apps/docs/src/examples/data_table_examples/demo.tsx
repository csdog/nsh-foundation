import { Clipboard, View, Text, signal } from "nsh";
import { DataTable, type DataTableSort, Input, Menu, MenuItem } from "nsh/base";
import { Button } from "nsh-foundation/native";

export function Example() {
  const payments = [
    {
      id: "m5gr84i9",
      status: "Success",
      email: "ken99@example.com",
      amount: "$316.00",
    },
    {
      id: "3u1reuv4",
      status: "Success",
      email: "Abe45@example.com",
      amount: "$242.00",
    },
    {
      id: "derv1ws0",
      status: "Processing",
      email: "Monserrat44@example.com",
      amount: "$837.00",
    },
    {
      id: "5kma53ae",
      status: "Success",
      email: "Silas22@example.com",
      amount: "$874.00",
    },
    {
      id: "bhqecj4p",
      status: "Failed",
      email: "carmella@example.com",
      amount: "$721.00",
    },
  ];
  const filter = signal("");
  const sort = signal<DataTableSort | null>(null);
  const notice = signal("");
  function rows() {
    const query = filter().trim().toLowerCase();
    const result = payments.filter((p) =>
      p.email.toLowerCase().includes(query),
    );
    const order = sort();
    if (order) {
      const sign = order.direction === "descending" ? -1 : 1;
      result.sort(
        (a, b) =>
          sign * a.email.toLowerCase().localeCompare(b.email.toLowerCase()),
      );
    }
    return result;
  }
  return (
    <View class="gap-3 w-full">
      <Input
        class="border border-border rounded-lg px-3 py-2"
        placeholder="Filter emails..."
        value={filter()}
        onChange={({ value }) => filter.set(value)}
      />
      <DataTable
        accessibilityLabel="Payments"
        class="h-64 w-full"
        columns={[
          { key: "status", title: "Status", width: 95 },
          { key: "email", title: "Email", sortable: true, width: 190, grow: 1 },
          { key: "amount", title: "Amount", width: 88 },
          { key: "id", title: "Actions", width: 74 },
        ]}
        data={rows()}
        sort={sort()}
        onSortChange={({ sort: next }) => sort.set(next)}
        empty={<Text>No results.</Text>}
        renderCell={({ key, text }) =>
          key !== "id" ? (
            <Text>{text}</Text>
          ) : (
            <Menu
              trigger={
                <Button variant="ghost">
                  <Text>•••</Text>
                </Button>
              }
              popupClass="bg-popover border border-border rounded-lg p-2 gap-2"
            >
              <MenuItem
                onSelect={async () => {
                  const result = await Clipboard.writeText(text);
                  notice.set(
                    result === "failed" ? "Copy failed" : "Payment ID: " + text,
                  );
                }}
              >
                <Text>Copy payment ID</Text>
              </MenuItem>
              <MenuItem
                onSelect={() =>
                  notice.set(payments.find((p) => p.id === text)?.email ?? "")
                }
              >
                <Text>View customer</Text>
              </MenuItem>
              <MenuItem onSelect={() => notice.set("Payment ID: " + text)}>
                <Text>View payment details</Text>
              </MenuItem>
            </Menu>
          )
        }
      />
      <Text>{notice()}</Text>
    </View>
  );
}
