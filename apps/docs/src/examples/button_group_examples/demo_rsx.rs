use components::{
    button::{Button, ButtonSize, ButtonVariant},
    button_group::ButtonGroup,
    dropdown_menu::*,
    rsx,
};
use nsh_core::prelude::*;
use nsh_icon::icon;
use nsh_icon_lucide::Lucide;

pub fn example() -> impl IntoElement {
    let selected = signal("");
    let button_group = || ButtonGroup::new("Message actions");
    let actions = rsx! {
        <ButtonGroup>
            <Button variant={ButtonVariant::Outline} onPress={move || selected.set("Archive")}>
                <Text>Archive</Text>
            </Button>
            <Button variant={ButtonVariant::Outline} onPress={move || selected.set("Report")}>
                <Text>Report</Text>
            </Button>
        </ButtonGroup>
    };
    let group = actions.control(move |join| {
        let more = Button::new("More Options")
            .variant(ButtonVariant::Outline)
            .size(ButtonSize::Icon)
            .icon_start(icon(Lucide::Ellipsis));
        DropdownMenu::new(
            DropdownMenuTrigger::render(join.apply(more.surface())),
            DropdownMenuContent::new()
                .align(Align::End)
                .child(
                    DropdownMenuItem::new("Mark as Read")
                        .icon_element(icon(Lucide::MailCheck))
                        .on_select(move || selected.set("Mark as Read")),
                )
                .child(
                    DropdownMenuItem::new("Snooze")
                        .icon_element(icon(Lucide::Clock))
                        .on_select(move || selected.set("Snooze")),
                ),
        )
    });
    rsx! {
        <Div class="items-center gap-2">
            {group}
            {text(move || SharedString::from(selected.get())).text_sm()}
        </Div>
    }
}
