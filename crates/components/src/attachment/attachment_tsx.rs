//! Native Shell TSX bindings.
use nsh_core::prelude::*;

#[derive(Debug, Clone, PartialEq, Props)]
pub struct AttachmentProps {
    pub title: Prop<SharedString>,
    pub description: Prop<SharedString>,
    pub src: Prop<Option<nsh_core::element::ImageSrc>>,
    pub state: Prop<Option<SharedString>>,
    pub size: Prop<Option<SharedString>>,
    #[prop(default)]
    pub preview: Prop<bool>,
    #[prop(default)]
    pub copy: Prop<bool>,
    #[prop(default)]
    pub removable: Prop<bool>,
}

#[derive(Debug, Clone, PartialEq, Event)]
pub enum AttachmentEvent {
    Preview,
    Copy,
    Remove,
}

/// A file card with independent preview, copy and remove actions.
#[component]
pub fn Attachment(props: AttachmentProps, cx: Scope<AttachmentEvent>) -> impl IntoElement {
    use crate::{attachment::*, ui::line_icon};
    dynamic(move || {
        let mut card = Attachment::new()
            .content(
                AttachmentContent::new(AttachmentTitle::new(props.title))
                    .description(AttachmentDescription::new(props.description)),
            )
            .size(match props.size.get().as_deref() {
                Some("sm") => AttachmentSize::Small,
                Some("xs") => AttachmentSize::ExtraSmall,
                _ => AttachmentSize::Default,
            })
            .state(move || match props.state.get().as_deref() {
                Some("uploading") => AttachmentState::Uploading,
                Some("processing") => AttachmentState::Processing,
                Some("error") => AttachmentState::Error,
                Some("idle") => AttachmentState::Idle,
                _ => AttachmentState::Done,
            });
        card = match props.src.get() {
            Some(src) => {
                card.orientation(AttachmentOrientation::Vertical)
                    .media(AttachmentMedia::image(
                        image(src)
                            .label(props.title)
                            .w_full()
                            .h_full()
                            .object_fit(ResizeMode::Cover),
                    ))
            }
            None if props.state.get().as_deref() == Some("uploading") => card.media(
                AttachmentMedia::icon(crate::spinner::Spinner::new().decorative()),
            ),
            None => {
                let path = match props.state.get().as_deref() {
                    Some("idle") => "M12 3a9 9 0 1 1 0 18 9 9 0 1 1 0-18M12 7v5l3 2",
                    Some("done") => "M5 12l5 5L20 7",
                    Some("error") => "M4 3h10l6 6v12H4zM14 3v6h6M12 10v4m0 3h.01",
                    _ if props.preview.get() => {
                        "M4 3h10l6 6v3M14 3v6h6M4 3v18h6M15 13a3 3 0 1 1 0 6 3 3 0 1 1 0-6M17 18l4 4"
                    }
                    _ if props.title.get().ends_with(".csv") => {
                        "M3 4h18v16H3zM3 10h18M3 15h18M9 10v10"
                    }
                    _ if props.title.get().ends_with(".tsx") => {
                        "M4 3h10l6 6v12H4zM14 3v6h6M10 12l-3 3 3 3M14 12l3 3-3 3"
                    }
                    _ => "M4 3h10l6 6v12H4zM14 3v6h6M8 12h8M8 16h8",
                };
                card.media(AttachmentMedia::icon(line_icon(path, 16.0)))
            }
        };
        if props.preview.get() {
            card = card.trigger(AttachmentTrigger::new(
                move || format!("Preview {}", props.title.get()),
                move || cx.emit(AttachmentEvent::Preview),
            ));
        }
        let mut actions = AttachmentActions::new();
        if props.copy.get() {
            actions = actions.child(AttachmentAction::with_icon(
                "Copy link",
                line_icon("M9 9h12v12H9zM6 15H3V3h12v3", 14.0),
                move || cx.emit(AttachmentEvent::Copy),
            ));
        }
        if props.removable.get() {
            actions = actions.child(AttachmentAction::with_icon(
                move || format!("Remove {}", props.title.get()),
                line_icon("M6 6l12 12M18 6 6 18", 12.0),
                move || cx.emit(AttachmentEvent::Remove),
            ));
        }
        if props.copy.get() || props.removable.get() {
            card = card.actions(actions);
        }
        card
    })
}

pub fn register(registry: &mut Registry) {
    registry.register::<Attachment>();
}
