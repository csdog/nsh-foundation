use std::{rc::Rc, sync::Arc, time::Duration};

use nsh_base::theme;
use nsh_core::{LayoutCurve, LayoutTransition, element::StyleRefinement, prelude::*};

pub(super) fn preview_width() -> Points {
    px((window().width.0 - 48.0).clamp(1.0, 300.0))
}

fn card_style(style: StyleRefinement) -> StyleRefinement {
    style
        .rounded(px(16.0))
        .overflow_hidden()
        .border(px(1.0))
        .border_color(|| theme().border)
        .bg(|| theme().popover)
        .text_color(|| theme().popover_foreground)
        .shadow_lg()
}

fn surface_style(style: StyleRefinement) -> StyleRefinement {
    style.w(preview_width).max_h(|| px(window().height.0 * 0.4))
}

type PreviewPress = Box<dyn Fn()>;

const OPEN_MS: u64 = 280;
const CLOSE_MS: u64 = 220;

/// Content and actions for the preview slot. Content factories may run more
/// than once during a transition, so store any persistent state outside them.
#[derive(Default)]
pub struct ContextMenuPreviewProps {
    pub children: Vec<Box<dyn Fn() -> AnyElement>>,
    pub accessibility_label: Option<SharedString>,
    pub test_id: Option<&'static str>,
    pub on_press: Option<Box<dyn Fn()>>,
}

/// A lifted view presented alongside the actions. This slot is not a menu item.
#[derive(Default)]
pub struct ContextMenuPreview {
    props: ContextMenuPreviewProps,
}

impl ContextMenuPreview {
    pub fn new() -> Self {
        Self::from_props(ContextMenuPreviewProps::default())
    }

    pub fn from_props(props: ContextMenuPreviewProps) -> Self {
        Self { props }
    }

    /// Build non-interactive preview content. The shared transition also
    /// renders it in an inert overlay, so keep state outside this factory.
    pub fn child<E: IntoElement>(mut self, child: impl Fn() -> E + 'static) -> Self {
        self.props
            .children
            .push(Box::new(move || child().into_element()));
        self
    }

    pub fn test_id(mut self, id: &'static str) -> Self {
        self.props.test_id = Some(id);
        self
    }

    /// An accessible name for the drawn preview action.
    pub fn accessibility_label(mut self, label: impl Into<SharedString>) -> Self {
        self.props.accessibility_label = Some(label.into());
        self
    }

    /// Commit the preview, e.g. open the document it represents.
    pub fn on_press(mut self, press: impl Fn() + 'static) -> Self {
        self.props.on_press = Some(Box::new(press));
        self
    }

    pub(super) fn into_parts(mut self) -> (Rc<Self>, Option<PreviewPress>) {
        let press = self.props.on_press.take();
        (Rc::new(self), press)
    }

    fn card(&self) -> View {
        view()
            .style_with(card_style)
            .children(self.props.children.iter().map(|build| build()))
    }

    pub(super) fn surface(&self) -> View {
        let mut surface = self.card().style_with(surface_style);
        if let Some(label) = &self.props.accessibility_label {
            surface = surface.label(label.clone());
        }
        if let Some(id) = self.props.test_id {
            surface = surface.test_id(id);
        }
        surface
    }
}

#[derive(Clone, Copy, PartialEq)]
struct Pair {
    trigger: Bounds<Points>,
    preview: Bounds<Points>,
}

fn geometry(rect: Bounds<Points>) -> [f32; 4] {
    let width = rect.size.width.0;
    let height = rect.size.height.0;
    [
        rect.origin.x.0 + width * 0.5,
        rect.origin.y.0 + height * 0.5,
        width,
        height,
    ]
}

async fn measure(reference: ElementRef) -> Option<Bounds<Points>> {
    let m = reference.measure().await?;
    let size = m.frame.size;
    (size.width.0 > 0.0 && size.height.0 > 0.0).then_some(Bounds {
        origin: m.page,
        size,
    })
}

// Leave the real trigger in place for focus and hit testing. In a single
// unclipped overlay, releasing one endpoint and mounting the other in the
// same commit lets NSH animate bounds, corners and content in either direction.
pub(super) fn lift(
    trigger: View,
    surface: View,
    open: Signal<bool>,
    preview: Rc<ContextMenuPreview>,
) -> (View, View) {
    let source = element_ref();
    let target = element_ref();
    let last = stored(None);
    let pair = signal(None::<Pair>);
    // NSH 0.9's browser renderer applies the end frame of a shared layout
    // immediately. Drive a single card with its animated transform bindings.
    // Animate absolute geometry in the UI thread. Replacing a timing driver
    // continues from its current value even if the anchor moves. This also
    // avoids waiting for a Web readback when a dismissal is interrupted.
    let web = cfg!(target_arch = "wasm32").then(|| {
        (
            std::array::from_fn::<_, 4, _>(|_| animated_value(0.0)),
            animated_value(0.0),
        )
    });
    let expanded = signal(false);
    let ready = signal(false);
    let task = stored(None::<Spawned<()>>);
    effect(move || {
        let opening = open.get();
        if let Some(previous) = task.replace(None) {
            previous.cancel();
        }
        if reduce_motion() || (!opening && last.get().is_none()) {
            if let Some((axes, opacity)) = web {
                for axis in axes {
                    axis.stop();
                }
                opacity.stop();
            }
            pair.set(None);
            last.replace(None);
            ready.set(opening);
            return;
        }
        task.replace(Some(spawn(async move {
            let mut destination = None;
            if opening {
                ready.set(false);
                // Placement is resolved after the menu mounts.
                for _ in 0..4 {
                    next_frame().await;
                    destination = measure(target).await;
                    if destination.is_some() {
                        break;
                    }
                }
            } else {
                // The popup may already be gone when a selection closes it.
                destination = measure(target).await.or(last.get());
            }
            if let (Some(trigger), Some(preview)) = (measure(source).await, destination) {
                last.replace(Some(preview));
                let bounds = Pair { trigger, preview };
                let previous = pair.get_untracked();
                if previous.is_none() || (opening && previous != Some(bounds)) {
                    if previous.is_none()
                        && let Some((axes, opacity)) = web
                    {
                        for (axis, value) in
                            axes.into_iter()
                                .zip(geometry(if opening { trigger } else { preview }))
                        {
                            axis.set(value);
                        }
                        opacity.set(if opening { 0.0 } else { 1.0 });
                    }
                    expanded.set(!opening);
                    pair.set(Some(bounds));
                    ready.set(false);
                    next_frame().await;
                }
                expanded.set(opening);
                let duration = if opening { OPEN_MS } else { CLOSE_MS };
                if let Some((axes, opacity)) = web {
                    let target = geometry(if opening { preview } else { trigger });
                    for (axis, value) in axes.into_iter().zip(target) {
                        drop(axis.timing(value, duration as f32, Easing::EaseInOut));
                    }
                    let end = if opening { 1.0 } else { 0.0 };
                    opacity
                        .timing(end, duration as f32, Easing::EaseInOut)
                        .await;
                } else {
                    set_timeout(Duration::from_millis(duration), || {}).await;
                }
                next_frame().await;
            }
            pair.set(None);
            ready.set(opening);
            if !opening {
                last.replace(None);
            }
        })));
    });
    let origin = view()
        .absolute()
        .inset_0()
        .pointer_events(PointerEvents::None)
        .element_ref(&source);
    let flight = dynamic(move || {
        pair.get().map(|bounds| {
            let layer = overlay()
                .inset_0()
                .pointer_events(PointerEvents::None)
                .focusable(false)
                .accessibility_elements_hidden(true);
            if let Some(([x, y, w, h], opacity)) = web {
                let to = bounds.preview;
                let [cx, cy, width, height] = geometry(to);
                return layer.child(
                    preview
                        .card()
                        .absolute()
                        .left(to.origin.x)
                        .top(to.origin.y)
                        .w(to.size.width)
                        .h(to.size.height)
                        .test_id("context-menu-preview-motion")
                        .bind_translate_x(&x.sub(cx))
                        .bind_translate_y(&y.sub(cy))
                        .bind_transform(nsh_core::TransformKind::ScaleX, &w.div(width))
                        .bind_transform(nsh_core::TransformKind::ScaleY, &h.div(height))
                        .bind_opacity(&opacity),
                );
            }
            let key: Arc<str> = format!("context-menu-preview-{:?}", source.node()).into();
            let preview = preview.clone();
            layer
                // Distinct row keys force a release and mount. A dynamic view
                // can be reconciled in place, leaving nothing for NSH to pair.
                .child(each(
                    move || vec![expanded.get()],
                    |side| *side,
                    move |side, _| {
                        let (card, rect, duration) = if side.get_untracked() {
                            (preview.card(), bounds.preview, OPEN_MS)
                        } else {
                            (view().rounded(px(10.0)), bounds.trigger, CLOSE_MS)
                        };
                        card.absolute()
                            .left(rect.origin.x)
                            .top(rect.origin.y)
                            .w(rect.size.width)
                            .h(rect.size.height)
                            .test_id("context-menu-preview-motion")
                            .shared_bounds(Some(key.clone()))
                            .shared_transition(Some(LayoutTransition::new(
                                LayoutCurve::EaseInEaseOut,
                                duration as f32,
                            )))
                    },
                ))
        })
    });
    (
        trigger.child(origin).child(flight),
        surface
            .element_ref(&target)
            .opacity(move || if ready.get() { 1.0_f32 } else { 0.0 }),
    )
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn geometry_uses_absolute_centers_for_moving_anchors() {
        for (x, y, w, h) in [
            (0., 0., 160., 40.),
            (10., 32., 300., 140.),
            (150., 24., 280., 120.),
        ] {
            let rect = Bounds {
                origin: point(px(x), px(y)),
                size: size(px(w), px(h)),
            };
            let [cx, cy, width, height] = geometry(rect);
            assert_eq!(
                (cx - width * 0.5, cy - height * 0.5, width, height),
                (x, y, w, h)
            );
        }
    }
}
