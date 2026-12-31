use nsh_base::{ScrollbarMode, scrollbar};
use nsh_core::element::palette;
use nsh_core::{Hsla, element::LayoutDirection, geometry::Axis, platform::Os, prelude::*};

const DESKTOP_SCROLLBAR_HEIGHT: f32 = 15.0;

use super::{create_is_compact, create_preview::PreviewStyle};

#[derive(Clone)]
pub(super) struct CanvasCapture(pub bool);

fn preview_width() -> f32 {
    window().width.0 - if create_is_compact() { 32.0 } else { 264.0 }
}

pub(super) fn preview_is_compact() -> bool {
    preview_width() < 768.0
}

pub(super) struct PreviewCanvas {
    pub compact: bool,
    pub track: Points,
    pub gap: Points,
    width: Points,
    direction: LayoutDirection,
}

impl PreviewCanvas {
    pub(super) fn new(style: &PreviewStyle, direction: LayoutDirection) -> Self {
        let viewport = preview_width();
        let compact = preview_is_compact();
        let (width, gap) = if compact {
            (2400.0, 16.0)
        } else if style.narrow_canvas {
            (2600.0, 24.0)
        } else if viewport >= 1600.0 {
            (3000.0, 48.0)
        } else {
            (3000.0, 40.0)
        };
        Self {
            compact,
            track: px((width - gap * 8.0) / 7.0),
            gap: px(gap),
            width: px(width),
            direction,
        }
    }

    pub(super) fn render(
        self,
        id: &'static str,
        backdrop: Hsla,
        border: Hsla,
        dark: bool,
        row: View,
    ) -> View {
        let content = row
            .test_id("create-preview-grid")
            .flex_row()
            .items_start()
            .flex_shrink_0()
            .w(self.width)
            .gap(self.gap)
            .p(self.gap);
        let isolated = use_context::<CanvasCapture>().is_some_and(|capture| capture.0);
        let has_scrollbar = !isolated && os() == Os::Web && is_desktop();
        let horizontal = element_ref();
        let remaining = signal(f32::INFINITY);
        let track = if dark {
            palette::NEUTRAL.shade(800)
        } else {
            palette::NEUTRAL.shade(50)
        };
        let thumb = if dark {
            palette::NEUTRAL.shade(400)
        } else {
            palette::NEUTRAL.shade(500)
        };
        view()
            .key(id)
            .relative()
            .test_id("create-theme-preview")
            .w_full()
            .h_full()
            .min_h(px(0.0))
            .min_w(px(0.0))
            .overflow_hidden()
            .bg(backdrop)
            .when(!isolated, |frame| {
                // A border inside the scroll frame takes two pixels from both axes.
                frame.rounded(px(18.0)).ring(px(1.0)).ring_color(border)
            })
            .child(
                scroll()
                    .test_id(id)
                    .element_ref(&horizontal)
                    .horizontal()
                    .direction(self.direction)
                    .w_full()
                    .h_full()
                    .scrollbar(false)
                    .child(
                        scroll()
                            .test_id("create-preview-vertical-scroll")
                            .w(self.width)
                            .h_full()
                            .flex_shrink_0()
                            .direction(self.direction)
                            .scrollbar(false)
                            .when(has_scrollbar, |viewport| {
                                viewport.on_scroll(move |event: &ScrollEvent| {
                                    let end = event.content_size.height - event.size.height;
                                    remaining.set((end.0 - event.offset.y.0).max(0.0));
                                })
                            })
                            .child(
                                view().child(content).child(
                                    has_scrollbar
                                        .then(|| view().h(px(DESKTOP_SCROLLBAR_HEIGHT)).bg(track)),
                                ),
                            ),
                    ),
            )
            .child(has_scrollbar.then(|| {
                when(
                    move || remaining.get() < DESKTOP_SCROLLBAR_HEIGHT,
                    move || {
                        scrollbar()
                            .scroll(horizontal)
                            .axis(Axis::Horizontal)
                            .mode(ScrollbarMode::Always)
                            // Native Shell reports the Web scroll offset from the physical left.
                            .direction(LayoutDirection::Ltr)
                            .accessibility_label("Preview horizontal scrollbar")
                            .test_id("create-preview-horizontal-bar")
                            .thumb_style(move |style| style.bg(thumb).rounded_full())
                            .absolute()
                            .left(px(0.0))
                            .right(px(0.0))
                            .bottom(move || px(-remaining.get()))
                            .h(px(DESKTOP_SCROLLBAR_HEIGHT))
                            .p(px(4.0))
                            .bg(track)
                    },
                )
            }))
    }
}
