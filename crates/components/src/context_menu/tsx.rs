//! TSX binding for a context menu with a lifted preview.
use nsh_core::prelude::*;

/// Register with the application's native module.
pub fn register(registry: &mut Registry) {
    registry.register::<ContextMenuPreview>();
    registry.register::<PositionedContextMenu>();
}

#[derive(Debug, Clone, PartialEq, Props)]
pub struct ContextMenuPreviewProps {
    /// Label of the trigger for the lifted content.
    pub trigger_label: Prop<SharedString>,
    /// Visible action titles, in presentation order.
    pub actions: Prop<Vec<SharedString>>,
    /// Accessible name of the preview.
    pub preview_label: Prop<SharedString>,
    /// Contents of the lifted card.
    pub children: Prop<Children>,
}

#[derive(Debug, Clone, PartialEq, Event)]
pub enum ContextMenuPreviewEvent {
    #[args(index)]
    Select(u32),
    PreviewPress,
}

/// Lift the trigger into a preview with selectable actions.
#[component]
pub fn ContextMenuPreview(
    props: ContextMenuPreviewProps,
    cx: Scope<ContextMenuPreviewEvent>,
) -> impl IntoElement {
    let trigger = view()
        .app_class("rounded-xl border border-border px-5 py-3")
        .child(text(props.trigger_label.get()));
    let preview = super::ContextMenuPreview::new()
        .accessibility_label(props.preview_label.get())
        .on_press(move || cx.emit(ContextMenuPreviewEvent::PreviewPress))
        .child(move || view().child(props.children));
    let mut menu = super::context_menu().trigger(trigger).preview(preview);
    for (index, label) in props.actions.get().into_iter().enumerate() {
        menu = menu.item(super::ContextMenuItem::new(label).on_select(move || {
            cx.emit(ContextMenuPreviewEvent::Select(index as u32));
        }));
    }
    menu
}

#[derive(Debug, Clone, PartialEq, Props)]
pub struct PositionedContextMenuProps {
    /// The view that receives the long press or secondary click.
    pub children: Prop<Children>,
    /// Preferred side of the pointer (top, right, bottom or left).
    pub side: Prop<SharedString>,
    /// Action titles in presentation order.
    pub actions: Prop<Vec<SharedString>>,
    /// Zero-based indices of unavailable actions.
    pub disabled_indices: Prop<Vec<u32>>,
}

#[derive(Debug, Clone, PartialEq, Event)]
pub enum PositionedContextMenuEvent {
    #[args(index)]
    Select(u32),
}

/// Open a Foundation menu on a preferred side of the pointer.
#[component]
pub fn PositionedContextMenu(
    props: PositionedContextMenuProps,
    cx: Scope<PositionedContextMenuEvent>,
) -> impl IntoElement {
    let side = match props.side.get().as_ref() {
        "top" => Placement::Top,
        "left" => Placement::Left,
        "right" => Placement::Right,
        _ => Placement::Bottom,
    };
    let trigger = view().child(props.children);
    let mut menu = super::context_menu().trigger(trigger).placement(side);
    let disabled = props.disabled_indices.get();
    for (index, label) in props.actions.get().into_iter().enumerate() {
        let index = index as u32;
        menu = menu.item(
            super::ContextMenuItem::new(label)
                .disabled(disabled.contains(&index))
                .on_select(move || cx.emit(PositionedContextMenuEvent::Select(index))),
        );
    }
    menu
}
