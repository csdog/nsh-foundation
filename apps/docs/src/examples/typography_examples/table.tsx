import { View, Text } from "nsh";
import { Table, TableBody, TableCell, TableRow } from "nsh/base";

export function Example() {
  return (
    <View class="gap-3 w-full max-w-96">
      <Table>
        <TableBody>
          <TableRow>
            <TableCell>
              <Text>Plan</Text>
            </TableCell>
            <TableCell>
              <Text>Price</Text>
            </TableCell>
          </TableRow>
        </TableBody>
      </Table>
    </View>
  );
}
