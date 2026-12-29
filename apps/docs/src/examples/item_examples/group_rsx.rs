use components::{
    button::{ButtonSize, ButtonVariant},
    item::ItemVariant,
    rsx,
    ui::muted,
};
use nsh_core::prelude::*;
use nsh_icon_lucide::{Lucide, icon};

pub fn example() -> impl IntoElement {
    let people = [
        ("shadcn", "CN", asset!("avatar-shadcn.jpg")),
        ("maxleiter", "LR", asset!("avatar-maxleiter.png")),
        ("evilrabbit", "ER", asset!("avatar-evilrabbit.png")),
    ];
    let invited = signal("");
    let rows = people.map(|(name, initials, portrait)| {
        rsx! {
            <Item variant={ItemVariant::Outline}>
                <ItemMedia>
                    <Avatar name={name} src={portrait} grayscale>
                        <AvatarFallback>{initials}</AvatarFallback>
                    </Avatar>
                </ItemMedia>
                <ItemContent>
                    <ItemTitle>{name}</ItemTitle>
                    <ItemDescription>{format!("{name}@vercel.com")}</ItemDescription>
                </ItemContent>
                <ItemActions>
                    <Button
                        variant={ButtonVariant::Ghost}
                        size={ButtonSize::Icon}
                        radius={99.0}
                        accessibilityLabel={format!("Invite {name}")}
                        onPress={move || invited.set(name)}
                    >
                        {icon(Lucide::Plus)}
                    </Button>
                </ItemActions>
            </Item>
        }
    });
    rsx! {
        <Div class="w-full max-w-md gap-3">
            <ItemGroup>{rows}</ItemGroup>
            {when(
                move || !invited.get().is_empty(),
                move || muted(move || format!("Invite selected · {}", invited.get())),
            )}
        </Div>
    }
}
