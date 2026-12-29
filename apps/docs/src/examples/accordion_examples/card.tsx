import { View, Text, signal } from "nsh";
import {
  Accordion,
  AccordionHeader,
  AccordionItem,
  AccordionPanel,
  AccordionTrigger,
} from "nsh/base";

export function Example() {
  const expanded = signal<string[]>(["plans"]);
  return (
    <View class="gap-3 w-full max-w-96">
      <Accordion
        value={expanded()}
        onChange={({ value }) => expanded.set(value)}
      >
        <AccordionItem
          value="plans"
          class="border border-border rounded-lg p-3"
        >
          <AccordionHeader>
            <AccordionTrigger class="py-2">
              <Text class="font-medium">
                What subscription plans do you offer?
              </Text>
            </AccordionTrigger>
          </AccordionHeader>
          <AccordionPanel>
            <Text class="text-sm pb-3">
              We offer three subscription tiers: Starter ($9/month),
              Professional ($29/month), and Enterprise ($99/month). Each plan
              includes increasing storage limits, API access, priority support,
              and team collaboration features.
            </Text>
          </AccordionPanel>
        </AccordionItem>
        <AccordionItem
          value="billing"
          class="border border-border rounded-lg p-3"
        >
          <AccordionHeader>
            <AccordionTrigger class="py-2">
              <Text class="font-medium">How does billing work?</Text>
            </AccordionTrigger>
          </AccordionHeader>
          <AccordionPanel>
            <Text class="text-sm pb-3">
              Billing occurs automatically at the start of each billing cycle.
              We accept all major credit cards, PayPal, and ACH transfers for
              enterprise customers. You'll receive an invoice via email after
              each payment.
            </Text>
          </AccordionPanel>
        </AccordionItem>
        <AccordionItem
          value="cancel"
          class="border border-border rounded-lg p-3"
        >
          <AccordionHeader>
            <AccordionTrigger class="py-2">
              <Text class="font-medium">How do I cancel my subscription?</Text>
            </AccordionTrigger>
          </AccordionHeader>
          <AccordionPanel>
            <Text class="text-sm pb-3">
              You can cancel your subscription anytime from your account
              settings. There are no cancellation fees or penalties. Your access
              will continue until the end of your current billing period.
            </Text>
          </AccordionPanel>
        </AccordionItem>
      </Accordion>
    </View>
  );
}
