use components::alert::{Alert, AlertDescription, AlertTitle};
use nsh_core::element::LayoutDirection;
use nsh_core::prelude::*;
use nsh_icon::icon;
use nsh_icon_lucide::Lucide;

pub fn preview() -> impl IntoElement {
    view()
        .w_full()
        .gap_4()
        .child(
            Alert::new()
                .direction(LayoutDirection::Rtl)
                .icon(icon(Lucide::CircleCheck))
                .title(AlertTitle::new("تم الدفع بنجاح"))
                .description(AlertDescription::new(
                    "تمت معالجة دفعتك البالغة 29.99 دولارًا. تم إرسال إيصال إلى عنوان بريدك الإلكتروني.",
                )),
        )
        .child(
            Alert::new()
                .direction(LayoutDirection::Rtl)
                .icon(icon(Lucide::Info))
                .title(AlertTitle::new("ميزة جديدة متاحة"))
                .description(AlertDescription::new(
                    "لقد أضفنا دعم الوضع الداكن. يمكنك تفعيله في إعدادات حسابك.",
                )),
        )
}
