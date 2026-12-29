import { View, Text, signal } from "nsh";
import { Link } from "nsh/base";
import { Icon } from "nsh-icon";
import { Button, Item } from "nsh-foundation/native";

export function Example() {
  const locales = [
    {
      language: "English",
      title: "Basic Item",
      description: "A simple item with title and description.",
      action: "Action",
      verified: "Your profile has been verified.",
      response: "Action selected in preview.",
    },
    {
      language: "Arabic",
      title: "عنصر أساسي",
      description: "عنصر بسيط يحتوي على عنوان ووصف.",
      action: "إجراء",
      verified: "تم التحقق من ملفك الشخصي.",
      response: "تم اختيار الإجراء في المعاينة.",
    },
    {
      language: "Hebrew",
      title: "פריט בסיסי",
      description: "פריט פשוט עם כותרת ותיאור.",
      action: "פעולה",
      verified: "הפרופיל שלך אומת.",
      response: "הפעולה נבחרה בתצוגה המקדימה.",
    },
  ];
  const locale = signal(locales[1]);
  const selected = signal(false);
  const rtl = () => locale().language !== "English";
  return (
    <View class="w-full max-w-md gap-6">
      <View class="flex-row flex-wrap justify-center gap-2">
        {locales.map((option) => (
          <Button
            variant="outline"
            size="small"
            onPress={() => {
              selected.set(false);
              locale.set(option);
            }}
          >
            <Text>{option.language}</Text>
          </Button>
        ))}
      </View>
      <Item
        rtl={rtl()}
        variant="outline"
        title={locale().title}
        description={locale().description}
        actions={
          <Button
            variant="outline"
            size="small"
            onPress={() => selected.set(true)}
          >
            <Text>{locale().action}</Text>
          </Button>
        }
      />
      <Link
        href="https://ui.shadcn.com/docs/components/base/item"
        class="w-full"
      >
        <Item
          rtl={rtl()}
          variant="outline"
          size="small"
          title={locale().verified}
          media={<Icon icon="asset:/@docs/lucide/badge-check.svg" size={20} />}
          actions={
            <Icon
              icon={
                rtl()
                  ? "asset:/@docs/lucide/chevron-left.svg"
                  : "asset:/@docs/lucide/chevron-right.svg"
              }
            />
          }
        />
      </Link>
      {selected() && (
        <Text class="text-sm text-muted-foreground">{locale().response}</Text>
      )}
    </View>
  );
}
