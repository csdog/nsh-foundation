//! Native Shell TSX bindings.
use nsh_core::prelude::*;

#[derive(Debug, Clone, Default, PartialEq, JsObject)]
pub struct TranscriptMessage {
    pub id: SharedString,
    pub body: SharedString,
    pub outgoing: bool,
    pub anchor: Option<bool>,
    pub entrance: Option<SharedString>,
}

#[derive(Debug, Clone, PartialEq, Props)]
pub struct MessageScrollerProps {
    /// Each message requires a stable, unique ID.
    pub messages: Prop<Vec<TranscriptMessage>>,
    /// A message ID, or the reserved commands "start" and "end".
    pub target: Prop<Option<SharedString>>,
    /// Increment to repeat a command even when the target is unchanged.
    #[prop(default)]
    pub request: Prop<u32>,
    pub opening: Prop<Option<SharedString>>,
    pub peek: Prop<Option<f32>>,
    #[prop(default)]
    pub preserve_history: Prop<bool>,
    #[prop(default)]
    pub disable_follow: Prop<bool>,
}

#[derive(Debug, Clone, PartialEq, Event)]
pub enum MessageScrollerEvent {
    #[args(anchor, visible, can_scroll_start, can_scroll_end)]
    ScrollState(Option<SharedString>, Vec<SharedString>, bool, bool),
}

/// Scroll a conversation to a specific message or the start or end.
#[component]
pub fn MessageScroller(
    props: MessageScrollerProps,
    cx: Scope<MessageScrollerEvent>,
) -> impl IntoElement {
    use crate::message_scroller::{
        MessageScrollAlign, MessageScroller, MessageScrollerHandle, MessageScrollerItem,
        OpeningPosition,
    };
    let handle = MessageScrollerHandle::new();
    let state = handle.state();
    effect(move || {
        let state = state.get();
        cx.emit(MessageScrollerEvent::ScrollState(
            state.current_anchor,
            state.visible_messages,
            state.can_scroll_start,
            state.can_scroll_end,
        ));
    });
    let viewport = MessageScroller::new(handle, move || {
        props
            .messages
            .get()
            .into_iter()
            .map(|msg| {
                let anchor = msg.anchor.unwrap_or(msg.outgoing);
                MessageScrollerItem::new(msg.id.clone(), msg).anchor(anchor)
            })
            .collect::<Vec<_>>()
    })
    .height(280.)
    .auto_scroll(!props.disable_follow.get())
    .preserve_scroll_on_prepend(props.preserve_history.get())
    .previous_item_peek(move || props.peek.get().unwrap_or(32.))
    .default_scroll_position(match props.opening.get().as_deref() {
        Some("start") => OpeningPosition::Start,
        Some("anchor") => OpeningPosition::LastAnchor,
        _ => OpeningPosition::End,
    })
    .render(|row| {
        let content = view()
            .app_class(move || {
                if row.with(|r| r.value.outgoing) {
                    Some(SharedString::from("p-3 bg-muted rounded-lg self-end"))
                } else {
                    Some(SharedString::from("p-3 self-start"))
                }
            })
            .child(text(move || row.with(|r| r.value.body.clone())));
        let entrance = row.get_untracked().value.entrance;
        let Some(preset) = entrance.filter(|_| !reduce_motion()) else {
            return content.into_element();
        };
        let (offset, easing) = match preset.as_ref() {
            "fade" => (0., Easing::Linear),
            "spring" => (46., Easing::Bezier(0.22, 1.30, 0.36, 1.)),
            _ => (22., Easing::Bezier(0.2, 0.8, 0.2, 1.)),
        };
        let y = animated_value(offset);
        let opacity = animated_value(0.);
        let _ = y.timing(0., 320., easing);
        let _ = opacity.timing(1., 230., Easing::Linear);
        content
            .bind_translate_y(&y)
            .bind_opacity(&opacity)
            .into_element()
    });
    effect(move || {
        let _request = props.request.get();
        if let Some(target) = props.target.get() {
            match target.as_ref() {
                "start" => handle.scroll_to_start(true),
                "end" => handle.scroll_to_end(true),
                _ => {
                    handle.scroll_to_message(target, MessageScrollAlign::Start, true);
                }
            }
        }
    });
    viewport
}

pub fn register(registry: &mut Registry) {
    registry.register::<MessageScroller>();
}
