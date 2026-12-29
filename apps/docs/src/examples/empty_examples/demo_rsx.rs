use components::{
    button::{ButtonSize, ButtonVariant},
    empty::*,
    rsx,
};
use nsh_core::prelude::*;
use nsh_icon::icon;
use nsh_icon_lucide::Lucide;
use nsh_icon_tabler::Tabler;

pub fn example() -> impl IntoElement {
    let empty = Empty::new;
    let empty_header = EmptyHeader::new;
    let empty_media = EmptyMedia::new;
    let empty_content = EmptyContent::new;
    let selected = signal("");
    rsx! {
        <Empty>
            <EmptyHeader>
                <EmptyMedia variant={EmptyMediaVariant::Icon}>
                    {icon(Tabler::FolderCode).size(px(20.0))}
                </EmptyMedia>
                {EmptyTitle::new("No Projects Yet")}
                {EmptyDescription::new("You haven't created any projects yet. Get started by creating your first project.")}
            </EmptyHeader>
            <EmptyContent>
                <Div class="flex-row flex-wrap justify-center gap-2">
                    <Button onPress={move || selected.set("Create Project")}>
                        <Text>Create Project</Text>
                    </Button>
                    <Button variant={ButtonVariant::Outline} onPress={move || selected.set("Import Project")}>
                        <Text>Import Project</Text>
                    </Button>
                </Div>
            </EmptyContent>
            <Button
                variant={ButtonVariant::Link}
                size={ButtonSize::Small}
                iconEnd={icon(Lucide::ArrowUpRight)}
                href="https://ui.shadcn.com/docs/components/base/empty"
            >
                <Text>Learn More</Text>
            </Button>
            {text(move || SharedString::from(selected.get())).text_sm()}
        </Empty>
    }
}
