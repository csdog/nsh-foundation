import { View, Text, signal } from "nsh";
import {
  Accordion,
  AccordionHeader,
  AccordionItem,
  AccordionPanel,
  AccordionTrigger,
} from "nsh/base";

export function Example() {
  const expanded = signal<string[]>(["item-1"]);
  return (
    <View class="gap-3 w-full max-w-96">
      <Accordion
        value={expanded()}
        onChange={({ value }) => expanded.set(value)}
      >
        <AccordionItem value="item-1" class="border-b border-border py-2">
          <AccordionHeader>
            <AccordionTrigger class="py-2">
              <Text class="font-medium">How do I reset my password?</Text>
            </AccordionTrigger>
          </AccordionHeader>
          <AccordionPanel>
            <Text class="text-sm pb-3">
              Click on 'Forgot Password' on the login page, enter your email
              address, and we'll send you a link to reset your password. The
              link will expire in 24 hours.
            </Text>
          </AccordionPanel>
        </AccordionItem>
        <AccordionItem value="item-2" class="border-b border-border py-2">
          <AccordionHeader>
            <AccordionTrigger class="py-2">
              <Text class="font-medium">
                Can I change my subscription plan?
              </Text>
            </AccordionTrigger>
          </AccordionHeader>
          <AccordionPanel>
            <Text class="text-sm pb-3">
              Yes, you can upgrade or downgrade your plan at any time from your
              account settings. Changes will be reflected in your next billing
              cycle.
            </Text>
          </AccordionPanel>
        </AccordionItem>
        <AccordionItem value="item-3" class="border-b border-border py-2">
          <AccordionHeader>
            <AccordionTrigger class="py-2">
              <Text class="font-medium">
                What payment methods do you accept?
              </Text>
            </AccordionTrigger>
          </AccordionHeader>
          <AccordionPanel>
            <Text class="text-sm pb-3">
              We accept all major credit cards, PayPal, and bank transfers. All
              payments are processed securely through our payment partners.
            </Text>
          </AccordionPanel>
        </AccordionItem>
      </Accordion>
    </View>
  );
}
