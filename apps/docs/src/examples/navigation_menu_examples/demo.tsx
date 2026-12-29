import { View, Text, openUrl, windowSize } from "nsh";
import { Button } from "nsh-foundation/native";
import { Menu, MenuItem } from "nsh/base";

const docs = "https://ui.shadcn.com/docs";
const start = [
  ["Introduction", docs],
  ["Installation", docs + "/installation"],
  ["Typography", docs + "/typography"],
];
const components = [
  "Alert Dialog",
  "Hover Card",
  "Progress",
  "Scroll Area",
  "Tabs",
  "Tooltip",
].map((label) => [
  label,
  docs + "/components/base/" + label.toLowerCase().replace(" ", "-"),
]);

export function Example() {
  function group(title: string, links: string[][]) {
    return (
      <Menu
        trigger={
          <View class="rounded-md px-2 py-2 hover:bg-accent">
            <Text>{title}</Text>
          </View>
        }
        popupClass="bg-popover border border-border rounded-lg p-1 min-w-48"
      >
        {links.map(([label, href]) => (
          <MenuItem
            class="p-2 rounded-md hover:bg-accent"
            onSelect={() => {
              void openUrl(href);
            }}
          >
            <Text>{label}</Text>
          </MenuItem>
        ))}
      </Menu>
    );
  }
  return (
    <View class="flex-row flex-wrap items-center gap-1">
      {group("Getting started", start)}
      {windowSize().width >= 768 && group("Components", components)}
      {group("With Icon", [
        ["ⓘ Introduction", docs],
        ["◌ Installation", docs + "/installation"],
        ["✓ Typography", docs + "/typography"],
      ])}
      <Button
        variant="ghost"
        onPress={() => {
          void openUrl(docs);
        }}
      >
        <Text>Docs</Text>
      </Button>
    </View>
  );
}
