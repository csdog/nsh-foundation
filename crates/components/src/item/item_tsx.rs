//! Native Shell TSX bindings.
use nsh_core::element::Slot;
use nsh_core::prelude::*;

#[derive(Debug, Clone, PartialEq, Props)]
pub struct ItemProps {
    pub title: Prop<SharedString>,
    pub description: Prop<Option<SharedString>>,
    #[prop(default)]
    pub variant: Prop<crate::item::ItemVariant>,
    #[prop(default)]
    pub size: Prop<crate::item::ItemSize>,
    pub media: Prop<Option<Slot>>,
    #[prop(default)]
    pub media_variant: Prop<crate::item::ItemMediaVariant>,
    pub actions: Prop<Option<Slot>>,
    pub header: Prop<Option<Slot>>,
    pub rtl: Prop<Option<bool>>,
}

/// A list row with a title, optional description, and leading and trailing slots.
#[component]
pub fn Item(props: ItemProps, _cx: Scope<NoEvent>) -> impl IntoElement {
    use crate::direction::{Direction, DirectionProvider, use_direction};
    use crate::item::{
        Item, ItemActions, ItemContent, ItemDescription, ItemHeader, ItemMedia, ItemTitle,
    };

    let ambient = use_direction();
    let direction = move || match props.rtl.get() {
        Some(true) => Direction::Rtl,
        Some(false) => Direction::Ltr,
        None => ambient.get(),
    };
    DirectionProvider::new(direction, move || {
        let mut content = ItemContent::new().title(ItemTitle::new(props.title));
        if let Some(description) = props.description.get() {
            content = content.description(ItemDescription::new(description));
        }
        let mut row = Item::new()
            .variant(props.variant.get())
            .size(props.size.get())
            .content(content);
        if props.header.get().is_some() {
            row = row.header(ItemHeader::new().child(props.header.place(|slot| slot)));
        }
        if props.media.get().is_some() {
            row = row.media(
                ItemMedia::new(props.media.place(|slot| slot)).variant(props.media_variant.get()),
            );
        }
        if props.actions.get().is_some() {
            row = row.actions(ItemActions::new().child(props.actions.place(|slot| slot)));
        }
        row
    })
}

pub fn register(registry: &mut Registry) {
    registry.register::<Item>();
}
