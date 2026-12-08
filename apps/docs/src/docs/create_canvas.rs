use nsh_core::{Hsla, element::LayoutDirection, prelude::*};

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

    pub(super) fn render(self, id: &'static str, backdrop: Hsla, border: Hsla, row: View) -> View {
        let content = row
            .test_id("create-preview-grid")
            .flex_row()
            .items_start()
            .flex_shrink_0()
            .w(self.width)
            .gap(self.gap)
            .p(self.gap);
        let isolated = use_context::<CanvasCapture>().is_some_and(|capture| capture.0);
        view()
            .key(id)
            .test_id("create-theme-preview")
            .w_full()
            .h_full()
            .min_h(px(0.0))
            .min_w(px(0.0))
            .overflow_hidden()
            .bg(backdrop)
            .when(!isolated, |frame| {
                frame.rounded(px(18.0)).border(px(1.0)).border_color(border)
            })
            .child(
                scroll()
                    .test_id(id)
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
                            .child(content),
                    ),
            )
    }
}
