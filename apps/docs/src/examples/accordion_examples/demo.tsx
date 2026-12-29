import { View, Text, signal } from "nsh";
import {
  Accordion,
  AccordionHeader,
  AccordionItem,
  AccordionPanel,
  AccordionTrigger,
} from "nsh/base";

export function Example() {
  const expanded = signal<string[]>(["shipping"]);
  return (
    <View class="gap-3 w-full max-w-96">
      <Accordion
        value={expanded()}
        onChange={({ value }) => expanded.set(value)}
      >
        <AccordionItem value="shipping" class="border-b border-border py-2">
          <AccordionHeader>
            <AccordionTrigger class="py-2">
              <Text class="font-medium">What are your shipping options?</Text>
            </AccordionTrigger>
          </AccordionHeader>
          <AccordionPanel>
            <Text class="text-sm pb-3">
              We offer standard (5-7 days), express (2-3 days), and overnight
              shipping. Free shipping on international orders.
            </Text>
          </AccordionPanel>
        </AccordionItem>
        <AccordionItem value="returns" class="border-b border-border py-2">
          <AccordionHeader>
            <AccordionTrigger class="py-2">
              <Text class="font-medium">What is your return policy?</Text>
            </AccordionTrigger>
          </AccordionHeader>
          <AccordionPanel>
            <Text class="text-sm pb-3">
              Returns accepted within 30 days. Items must be unused and in
              original packaging. Refunds processed within 5-7 business days.
            </Text>
          </AccordionPanel>
        </AccordionItem>
        <AccordionItem value="support" class="border-b border-border py-2">
          <AccordionHeader>
            <AccordionTrigger class="py-2">
              <Text class="font-medium">
                How can I contact customer support?
              </Text>
            </AccordionTrigger>
          </AccordionHeader>
          <AccordionPanel>
            <Text class="text-sm pb-3">
              Reach us via email, live chat, or phone. We respond within 24
              hours during business days.
            </Text>
          </AccordionPanel>
        </AccordionItem>
      </Accordion>
    </View>
  );
}
