import { View, Text } from "nsh";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "nsh/base";

export function Example() {
  const invoices = [
    { id: "INV001", status: "Paid", amount: 250 },
    { id: "INV002", status: "Pending", amount: 150 },
    { id: "INV003", status: "Paid", amount: 350 },
  ];
  return (
    <View style={{ direction: "rtl" }} class="gap-3 w-full max-w-96">
      <Table>
        <TableHeader>
          <TableRow>
            <TableHead>
              <Text>Invoice</Text>
            </TableHead>
            <TableHead>
              <Text>Status</Text>
            </TableHead>
            <TableHead>
              <Text>Amount</Text>
            </TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {invoices.map((invoice) => (
            <TableRow>
              <TableCell>
                <Text>{invoice.id}</Text>
              </TableCell>
              <TableCell>
                <Text>{invoice.status}</Text>
              </TableCell>
              <TableCell>
                <Text>{invoice.amount}</Text>
              </TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </View>
  );
}
