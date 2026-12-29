import { View, Text, signal } from "nsh";
import {
  Accordion,
  AccordionHeader,
  AccordionItem,
  AccordionPanel,
  AccordionTrigger,
} from "nsh/base";

export function Example() {
  const expanded = signal<string[]>([]);
  return (
    <View class="gap-3 w-full max-w-96">
      <Accordion
        value={expanded()}
        onChange={({ value }) => expanded.set(value)}
      >
        <AccordionItem value="item-1" class="border-b border-border py-2">
          <AccordionHeader>
            <AccordionTrigger class="py-2">
              <Text class="font-medium">Can I access my account history?</Text>
            </AccordionTrigger>
          </AccordionHeader>
          <AccordionPanel>
            <Text class="text-sm pb-3">
              Yes, you can view your complete account history including all
              transactions, plan changes, and support tickets in the Account
              History section of your dashboard.
            </Text>
          </AccordionPanel>
        </AccordionItem>
        <AccordionItem
          value="item-2"
          disabled
          class="border-b border-border py-2"
        >
          <AccordionHeader>
            <AccordionTrigger class="py-2">
              <Text class="font-medium">Premium feature information</Text>
            </AccordionTrigger>
          </AccordionHeader>
          <AccordionPanel>
            <Text class="text-sm pb-3">
              This section contains information about premium features. Upgrade
              your plan to access this content.
            </Text>
          </AccordionPanel>
        </AccordionItem>
        <AccordionItem value="item-3" class="border-b border-border py-2">
          <AccordionHeader>
            <AccordionTrigger class="py-2">
              <Text class="font-medium">How do I update my email address?</Text>
            </AccordionTrigger>
          </AccordionHeader>
          <AccordionPanel>
            <Text class="text-sm pb-3">
              You can update your email address in your account settings. You'll
              receive a verification email at your new address to confirm the
              change.
            </Text>
          </AccordionPanel>
        </AccordionItem>
      </Accordion>
    </View>
  );
}
