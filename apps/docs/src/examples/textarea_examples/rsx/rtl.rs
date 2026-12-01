use components::{button::{Button, ButtonSize, ButtonVariant}, rsx};
use nsh_core::prelude::*;

pub fn example() -> impl IntoElement {
    let language = signal(1_usize);
    let draft = signal(String::new());
    let help = element_ref();
    let translations = [
        ("English", LayoutDirection::Ltr, "Feedback", "Your feedback helps us improve...", "Share your thoughts about our service."),
        ("Arabic", LayoutDirection::Rtl, "التعليقات", "تعليقاتك تساعدنا على التحسين...", "شاركنا أفكارك حول خدمتنا."),
        ("Hebrew", LayoutDirection::Rtl, "משוב", "המשוב שלך עוזר לנו להשתפר...", "שתף את מחשבותיך על השירות שלנו."),
    ];
    let translation = move || translations[language.get()];

    rsx! {
        <View class="w-full max-w-80 gap-4">
            <View class="flex-row flex-wrap justify-center gap-1">
                {translations.into_iter().enumerate().map(|(index, (name, ..))| {
                    Button::new(name)
                        .variant(ButtonVariant::Outline)
                        .size(ButtonSize::Small)
                        .on_press(move || language.set(index))
                }).collect::<Vec<_>>()}
            </View>
            <View class="gap-2" direction={move || translation().1}>
                {text(move || translation().2)}
                <Textarea
                    accessibilityLabel={move || SharedString::from(translation().2)}
                    placeholder={move || translation().3.to_owned()}
                    direction={move || translation().1}
                    value={draft}
                    onChange={move |text: &str| draft.set(text.to_owned())}
                    accessibilityDescribedBy={Some(help)}
                />
                {text(move || translation().4).app_class("text-muted-foreground").element_ref(&help)}
            </View>
        </View>
    }
}
