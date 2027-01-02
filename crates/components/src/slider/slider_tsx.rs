//! Native Shell TSX bindings.
use nsh_core::prelude::*;

#[derive(Debug, Clone, PartialEq, Props)]
pub struct SliderProps {
    /// Override the ambient direction of horizontal tracks and arrow keys.
    pub rtl: Prop<Option<bool>>,
    /// Accessible names in thumb order. Defaults to numbered values.
    #[prop(default)]
    pub labels: Prop<Vec<SharedString>>,
    pub values: Prop<Vec<f64>>,
    pub step: Prop<Option<f64>>,
    #[prop(default)]
    pub disabled: Prop<bool>,
    #[prop(default)]
    pub vertical: Prop<bool>,
}

#[derive(Debug, Clone, PartialEq, Event)]
pub enum SliderEvent {
    #[args(values)]
    Change(Vec<f64>),
}

fn render_slider<const N: usize>(
    initial: [f64; N],
    props: SliderProps,
    cx: Scope<SliderEvent>,
) -> AnyElement {
    use crate::direction::{Direction, use_direction};
    use crate::slider::{Slider, SliderOrientation};
    let ambient = use_direction();
    let values = signal(initial);
    effect(move || {
        if let Ok(next) = <[f64; N]>::try_from(props.values.get()) {
            if next != values.get_untracked() {
                values.set(next);
            }
        }
    });
    let mut slider = Slider::new(initial);
    if let Ok(labels) = <[SharedString; N]>::try_from(props.labels.get()) {
        slider = slider.labels(labels);
    }
    slider
        .direction(move || match props.rtl.get() {
            Some(true) => Direction::Rtl,
            Some(false) => Direction::Ltr,
            None => ambient.get(),
        })
        .value(values)
        .step(props.step.get().unwrap_or(1.))
        .orientation(if props.vertical.get() {
            SliderOrientation::Vertical
        } else {
            SliderOrientation::Horizontal
        })
        .disabled(props.disabled)
        .on_value_change(move |next| cx.emit(SliderEvent::Change(next.to_vec())))
        .into_element()
}

/// Controlled slider with one, two or three thumbs.
#[component]
pub fn Slider(props: SliderProps, cx: Scope<SliderEvent>) -> impl IntoElement {
    match props.values.get().as_slice() {
        [a] => render_slider([*a], props, cx),
        [a, b] => render_slider([*a, *b], props, cx),
        [a, b, c] => render_slider([*a, *b, *c], props, cx),
        _ => view().into_element(),
    }
}

pub fn register(registry: &mut Registry) {
    registry.register::<Slider>();
}
