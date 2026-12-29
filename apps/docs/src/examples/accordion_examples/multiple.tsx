import { View, Text, signal } from "nsh";
import {
  Accordion,
  AccordionHeader,
  AccordionItem,
  AccordionPanel,
  AccordionTrigger,
} from "nsh/base";

export function Example() {
  const expanded = signal<string[]>(["notifications"]);
  return (
    <View class="gap-3 w-full max-w-96">
      <Accordion
        multiple
        value={expanded()}
        onChange={({ value }) => expanded.set(value)}
      >
        <AccordionItem
          value="notifications"
          class="border-b border-border py-2"
        >
          <AccordionHeader>
            <AccordionTrigger class="py-2">
              <Text class="font-medium">Notification Settings</Text>
            </AccordionTrigger>
          </AccordionHeader>
          <AccordionPanel>
            <Text class="text-sm pb-3">
              Manage how you receive notifications. You can enable email alerts
              for updates or push notifications for mobile devices.
            </Text>
          </AccordionPanel>
        </AccordionItem>
        <AccordionItem value="privacy" class="border-b border-border py-2">
          <AccordionHeader>
            <AccordionTrigger class="py-2">
              <Text class="font-medium">Privacy & Security</Text>
            </AccordionTrigger>
          </AccordionHeader>
          <AccordionPanel>
            <Text class="text-sm pb-3">
              Control your privacy settings and security preferences. Enable
              two-factor authentication, manage connected devices, review active
              sessions, and configure data sharing preferences. You can also
              download your data or delete your account.
            </Text>
          </AccordionPanel>
        </AccordionItem>
        <AccordionItem value="billing" class="border-b border-border py-2">
          <AccordionHeader>
            <AccordionTrigger class="py-2">
              <Text class="font-medium">Billing & Subscription</Text>
            </AccordionTrigger>
          </AccordionHeader>
          <AccordionPanel>
            <Text class="text-sm pb-3">
              View your current plan, payment history, and upcoming invoices.
              Update your payment method, change your subscription tier, or
              cancel your subscription.
            </Text>
          </AccordionPanel>
        </AccordionItem>
      </Accordion>
    </View>
  );
}
