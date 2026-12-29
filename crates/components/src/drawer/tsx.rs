//! Native Shell TSX bindings for Drawer parts.

use nsh_core::prelude::*;

use super::{Drawer, DrawerContext, drawer_from_root};
use crate::ui::{Variant, button_container};

/// Registers the Drawer components in the app's native module.
pub fn register(registry: &mut Registry) {
    registry
        .register::<DrawerRoot>()
        .register::<DrawerTrigger>()
        .register::<DrawerContent>()
        .register::<DrawerClose>();
}

#[derive(Debug, Clone, PartialEq, Props)]
pub struct DrawerRootProps {
    pub children: Prop<Children>,
}

/// Shares an open state with its Drawer parts.
#[component]
pub fn DrawerRoot(props: DrawerRootProps, _cx: Scope<NoEvent>) -> impl IntoElement {
    let drawer = use_context::<DrawerContext>()
        .map(|parent| Drawer::nested(parent.0))
        .unwrap_or_else(|| Drawer::new(signal(false)));
    provide_context(DrawerContext(drawer));
    view().child(props.children)
}

#[derive(Debug, Clone, PartialEq, Props)]
pub struct DrawerTriggerProps {
    pub accessibility_label: Prop<Option<SharedString>>,
    pub children: Prop<Children>,
}

/// Opens the nearest DrawerRoot.
#[component]
pub fn DrawerTrigger(props: DrawerTriggerProps, _cx: Scope<NoEvent>) -> impl IntoElement {
    super::drawer_trigger()
        .accessibility_label(props.accessibility_label)
        .child(props.children)
}

#[derive(Debug, Clone, Copy, PartialEq, Default, PropEnum)]
pub enum DrawerSide {
    Left,
    Top,
    Right,
    #[default]
    Bottom,
}

#[derive(Debug, Clone, PartialEq, Props)]
pub struct DrawerContentProps {
    #[prop(default)]
    pub side: Prop<DrawerSide>,
    pub height: Prop<Option<f32>>,
    pub width: Prop<Option<f32>>,
    pub inset: Prop<Option<f32>>,
    #[prop(default)]
    pub swipe_handle: Prop<bool>,
    #[prop(default)]
    pub non_modal: Prop<bool>,
    /// Snap between the compact (31 rem) and full height positions.
    #[prop(default)]
    pub snap_to_full: Prop<bool>,
    #[prop(default)]
    pub centered: Prop<bool>,
    pub accessibility_label: Prop<SharedString>,
    pub children: Prop<Children>,
}

/// The Drawer panel and its window layer.
#[component]
pub fn DrawerContent(props: DrawerContentProps, _cx: Scope<NoEvent>) -> impl IntoElement {
    super::DrawerContent::from_root(props.accessibility_label, move || {
        view().child(props.children)
    })
    .options(move || {
        use super::{Direction, DrawerOptions, Modality, SnapPoint};
        DrawerOptions {
            direction: match props.side.get() {
                DrawerSide::Top => Direction::Up,
                DrawerSide::Bottom => Direction::Down,
                DrawerSide::Left => Direction::Left,
                DrawerSide::Right => Direction::Right,
            },
            width: props.width.get(),
            height: props.height.get(),
            inset: props.inset.get().unwrap_or(8.),
            show_swipe_handle: props.swipe_handle.get(),
            centered: props.centered.get(),
            modality: if props.non_modal.get() {
                Modality::NonModal
            } else {
                Modality::Modal
            },
            disable_outside_dismissal: props.non_modal.get(),
            snap_points: if props.snap_to_full.get() {
                &[SnapPoint::Rem(31.), SnapPoint::Fraction(1.)]
            } else {
                &[]
            },
        }
    })
}

#[derive(Debug, Clone, PartialEq, Props)]
pub struct DrawerCloseProps {
    pub accessibility_label: Prop<Option<SharedString>>,
    pub children: Prop<Children>,
}

/// Closes the nearest DrawerRoot.
#[component]
pub fn DrawerClose(props: DrawerCloseProps, _cx: Scope<NoEvent>) -> impl IntoElement {
    super::DrawerClose::render(
        drawer_from_root(),
        button_container(Variant::Primary)
            .optional_label(props.accessibility_label)
            .child(props.children),
    )
}
