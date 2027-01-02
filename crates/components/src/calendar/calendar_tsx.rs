//! Native Shell TSX bindings.
use nsh_core::prelude::*;

#[derive(Debug, Clone, PartialEq, Props)]
pub struct CalendarProps {
    pub default_value: Prop<Option<SharedString>>,
    pub cell_size: Prop<Option<f32>>,
    #[prop(default)]
    pub week_numbers: Prop<bool>,
    #[prop(default)]
    pub persian: Prop<bool>,
    #[prop(default)]
    pub rtl: Prop<bool>,
}

#[derive(Debug, Clone, PartialEq, Event)]
pub enum CalendarEvent {
    #[args(value)]
    Change(SharedString),
}

/// Local civil date picker with Foundation's alternate calendar and week numbers.
#[component]
pub fn Calendar(props: CalendarProps, cx: Scope<CalendarEvent>) -> impl IntoElement {
    use crate::calendar::{Calendar, local_today};
    let date = props
        .default_value
        .get()
        .and_then(|s| s.parse::<chrono::NaiveDate>().ok())
        .unwrap_or_else(local_today);
    let mut calendar = Calendar::new()
        .default_value(date)
        .persian(props.persian.get())
        .week_numbers(props.week_numbers.get())
        .rtl(props.rtl.get())
        .on_change(move |date| {
            cx.emit(CalendarEvent::Change(
                date.format("%Y-%m-%d").unwrap_or_default().into(),
            ))
        });
    if let Some(size) = props.cell_size.get() {
        calendar = calendar.cell_size(size);
    }
    calendar
}

pub fn register(registry: &mut Registry) {
    registry.register::<Calendar>();
}
