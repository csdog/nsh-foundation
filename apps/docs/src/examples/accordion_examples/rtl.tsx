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
    <View style={{ direction: "rtl" }} class="gap-3 w-full max-w-96">
      <Accordion
        value={expanded()}
        onChange={({ value }) => expanded.set(value)}
      >
        <AccordionItem value="item-1" class="border-b border-border py-2">
          <AccordionHeader>
            <AccordionTrigger class="py-2">
              <Text class="font-medium">
                كيف يمكنني إعادة تعيين كلمة المرور؟
              </Text>
            </AccordionTrigger>
          </AccordionHeader>
          <AccordionPanel>
            <Text class="text-sm pb-3">
              انقر على 'نسيت كلمة المرور' في صفحة تسجيل الدخول، أدخل عنوان بريدك
              الإلكتروني، وسنرسل لك رابطًا لإعادة تعيين كلمة المرور. سينتهي
              صلاحية الرابط خلال 24 ساعة.
            </Text>
          </AccordionPanel>
        </AccordionItem>
        <AccordionItem value="item-2" class="border-b border-border py-2">
          <AccordionHeader>
            <AccordionTrigger class="py-2">
              <Text class="font-medium">
                هل يمكنني تغيير خطة الاشتراك الخاصة بي؟
              </Text>
            </AccordionTrigger>
          </AccordionHeader>
          <AccordionPanel>
            <Text class="text-sm pb-3">
              نعم، يمكنك ترقية أو تخفيض خطتك في أي وقت من إعدادات حسابك. ستظهر
              التغييرات في دورة الفوترة التالية.
            </Text>
          </AccordionPanel>
        </AccordionItem>
        <AccordionItem value="item-3" class="border-b border-border py-2">
          <AccordionHeader>
            <AccordionTrigger class="py-2">
              <Text class="font-medium">ما هي طرق الدفع التي تقبلونها؟</Text>
            </AccordionTrigger>
          </AccordionHeader>
          <AccordionPanel>
            <Text class="text-sm pb-3">
              نقبل جميع بطاقات الائتمان الرئيسية و PayPal والتحويلات المصرفية.
              تتم معالجة جميع المدفوعات بأمان من خلال شركاء الدفع لدينا.
            </Text>
          </AccordionPanel>
        </AccordionItem>
      </Accordion>
    </View>
  );
}
