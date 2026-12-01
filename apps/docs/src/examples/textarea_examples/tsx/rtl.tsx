import { Text, View, signal } from "nsh";
import { Button, Textarea } from "nsh-foundation/native";

const translations = {
  English: ["ltr", "Feedback", "Your feedback helps us improve...", "Share your thoughts about our service."],
  Arabic: ["rtl", "التعليقات", "تعليقاتك تساعدنا على التحسين...", "شاركنا أفكارك حول خدمتنا."],
  Hebrew: ["rtl", "משוב", "המשוב שלך עוזר לנו להשתפר...", "שתף את מחשבותיך על השירות שלנו."],
} as const;

export function Example() {
  const language = signal<keyof typeof translations>("Arabic");
  const draft = signal("");
  const translation = () => translations[language()];

  return (
    <View class="w-full max-w-80 gap-4">
      <View class="flex-row flex-wrap justify-center gap-1">
        <Each of={Object.keys(translations) as (keyof typeof translations)[]}>
          {(name) => (
            <Button variant="outline" size="small" onPress={() => language.set(name())}>
              <Text>{name()}</Text>
            </Button>
          )}
        </Each>
      </View>
      <View class="gap-2" style={{ direction: translation()[0] }}>
        <Text>{translation()[1]}</Text>
        <Textarea
          accessibilityLabel={translation()[1]}
          accessibilityDescription={translation()[3]}
          placeholder={translation()[2]}
          style={{ direction: translation()[0] }}
          value={draft()}
          onChange={({ value }) => draft.set(value)}
        />
        <Text class="text-muted-foreground">{translation()[3]}</Text>
      </View>
    </View>
  );
}
