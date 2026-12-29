import { View, signal } from "nsh";
import { DataTable, Pagination } from "nsh/base";

export function Example() {
  const invoices = [
    { id: "INV001", status: "Paid", amount: 250 },
    { id: "INV002", status: "Pending", amount: 150 },
    { id: "INV003", status: "Paid", amount: 350 },
  ];
  const page = signal(1);
  return (
    <View class="gap-3 w-full max-w-96">
      <DataTable
        class="h-48 w-full"
        columns={[
          { key: "id", title: "Invoice" },
          { key: "status", title: "Status" },
          { key: "amount", title: "Amount" },
        ]}
        data={invoices.slice(page() - 1, page())}
      />
      <Pagination
        page={page()}
        totalPages={3}
        onChange={({ page: next }) => page.set(next)}
      />
    </View>
  );
}
