import { View, Text, signal } from "nsh";
import { Pagination } from "nsh/base";

export function Example() {
  const page = signal(1);
  return (
    <View style={{ direction: "rtl" }} class="gap-3 w-full max-w-96">
      <Pagination
        page={page()}
        totalPages={12}
        onChange={({ page: next }) => page.set(next)}
      />
      <Text>Page {page()}</Text>
    </View>
  );
}
