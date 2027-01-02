//! Native Shell TSX bindings.
use crate::card;
use nsh_core::element::Slot;
use nsh_core::prelude::*;

#[derive(Debug, Clone, PartialEq, Props)]
pub struct CardProps {
    pub title: Prop<SharedString>,
    pub description: Prop<Option<SharedString>>,
    pub media: Prop<Option<Slot>>,
    pub spacing: Prop<Option<f32>>,
    #[prop(default)]
    pub small: Prop<bool>,
    #[prop(default)]
    pub edge_to_edge: Prop<bool>,
    pub children: Prop<Children>,
}

/// A titled card with optional media and arbitrary body content.
#[component]
pub fn Card(props: CardProps, _cx: Scope<NoEvent>) -> impl IntoElement {
    let mut header = card::CardHeader::new().title(card::CardTitle::new(props.title));
    if let Some(description) = props.description.get() {
        header = header.description(card::CardDescription::new(description));
    }
    let mut content = card::CardContent::new(props.children);
    if props.edge_to_edge.get() {
        content = content.edge_to_edge();
    }
    let mut card = card::Card::new().header(header).content(content);
    if props.media.get().is_some() {
        card = card.media(props.media.place(|slot| slot));
    }
    if let Some(spacing) = props.spacing.get() {
        card = card.spacing(spacing);
    }
    if props.small.get() {
        card = card.size(card::CardSize::Small);
    }
    card
}

pub fn register(registry: &mut Registry) {
    registry.register::<Card>();
}
