use components::{field::*, rsx, select::*};
use nsh_core::prelude::*;

pub fn example() -> impl IntoElement {
    let field = Field::new;
    let expiry =
        |label: &'static str, placeholder: &'static str, range: std::ops::RangeInclusive<u16>| {
            let mut options = SelectContent::new();
            for n in range {
                let value = format!("{n:02}");
                options = options.item(SelectItem::new(value.clone(), value));
            }
            Select::new(
                label,
                SelectTrigger::new(SelectValue::new(placeholder)),
                options,
            )
        };
    rsx! {
        <Div class="w-full max-w-sm flex-row gap-2">
            <Field class="flex-1">
                {FieldLabel::new("Month")}
                {expiry("Month", "MM", 1..=12)}
            </Field>
            <Field class="flex-1">
                {FieldLabel::new("Year")}
                {expiry("Year", "YYYY", 2026..=2035)}
            </Field>
        </Div>
    }
}
