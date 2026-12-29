import { View, Text, signal } from "nsh";
import {
  Accordion,
  AccordionHeader,
  AccordionItem,
  AccordionPanel,
  AccordionTrigger,
} from "nsh/base";

export function Example() {
  const expanded = signal<string[]>(["billing"]);
  return (
    <View class="gap-3 w-full max-w-96">
      <Accordion
        value={expanded()}
        onChange={({ value }) => expanded.set(value)}
      >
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
              We offer monthly and annual subscription plans. Billing is charged
              at the beginning of each cycle, and you can cancel anytime. All
              plans include automatic backups, 24/7 support, and unlimited team
              members.
            </Text>
          </AccordionPanel>
        </AccordionItem>
        <AccordionItem
          value="security"
          class="border border-border rounded-lg p-3"
        >
          <AccordionHeader>
            <AccordionTrigger class="py-2">
              <Text class="font-medium">Is my data secure?</Text>
            </AccordionTrigger>
          </AccordionHeader>
          <AccordionPanel>
            <Text class="text-sm pb-3">
              Yes. We use end-to-end encryption, SOC 2 Type II compliance, and
              regular third-party security audits. All data is encrypted at rest
              and in transit using industry-standard protocols.
            </Text>
          </AccordionPanel>
        </AccordionItem>
        <AccordionItem
          value="integration"
          class="border border-border rounded-lg p-3"
        >
          <AccordionHeader>
            <AccordionTrigger class="py-2">
              <Text class="font-medium">What integrations do you support?</Text>
            </AccordionTrigger>
          </AccordionHeader>
          <AccordionPanel>
            <Text class="text-sm pb-3">
              We integrate with 500+ popular tools including Slack, Zapier,
              Salesforce, HubSpot, and more. You can also build custom
              integrations using our REST API and webhooks.
            </Text>
          </AccordionPanel>
        </AccordionItem>
      </Accordion>
    </View>
  );
}
