use components::{command::*, rsx};
use nsh_core::prelude::*;
use nsh_icon::icon;
use nsh_icon_lucide::Lucide;

pub fn example() -> impl IntoElement {
    let selected = signal(String::new());
    let command = || {
        Command::new(
            "Command search",
            [
                CommandItem::new("calendar", "Calendar").group("Suggestions"),
                CommandItem::new("emoji", "Search Emoji").group("Suggestions"),
                CommandItem::new("calculator", "Calculator")
                    .group("Suggestions")
                    .disabled(true),
                CommandItem::new("profile", "Profile")
                    .group("Settings")
                    .shortcut("mod+p"),
                CommandItem::new("billing", "Billing")
                    .group("Settings")
                    .shortcut("mod+b"),
                CommandItem::new("settings", "Settings")
                    .group("Settings")
                    .shortcut("mod+s"),
            ],
        )
    };
    let row = |item: &CommandEntry| {
        let symbol = match item.id.as_str() {
            "calendar" => Lucide::Calendar,
            "emoji" => Lucide::FaceSlightlySmiling,
            "calculator" => Lucide::Calculator,
            "profile" => Lucide::User,
            "billing" => Lucide::CreditCard,
            _ => Lucide::Settings,
        };
        rsx! {
            <Div class="flex-row items-center gap-2">
                {icon(symbol)}
                {text(item.label.clone()).text_sm()}
            </Div>
        }
    };
    rsx! {
        <Div class="w-full max-w-sm gap-2">
            <Command renderItem={row} onSelect={move |id| selected.set(format!("Selected: {id}"))} />
            {text(move || selected.get()).text_sm()}
        </Div>
    }
}
