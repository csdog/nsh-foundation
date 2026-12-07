use nsh_core::{
    SvgPaint,
    canvas::{LineCap, LineJoin},
    prelude::*,
};

pub(super) struct PreviewStyle {
    pub padding: f32,
    pub gap: f32,
    pub card_radius: f32,
    pub button_radius: f32,
    pub button_height: f32,
    pub body_size: f32,
    pub button_size: f32,
}

impl PreviewStyle {
    pub fn from_preset(style: &str) -> Self {
        // Card spacing, button dimensions and corner treatment follow the
        // corresponding Base UI registry specimens.
        let (padding, gap, card_radius, button_radius, button_height, body_size, button_size) =
            match style {
                "vega" => (24.0, 24.0, 12.0, 8.0, 36.0, 14.0, 14.0),
                "maia" => (24.0, 24.0, 18.0, 28.0, 36.0, 14.0, 14.0),
                "lyra" => (16.0, 16.0, 0.0, 0.0, 32.0, 12.0, 12.0),
                "mira" => (16.0, 12.0, 8.0, 8.0, 28.0, 12.0, 12.0),
                "luma" => (24.0, 24.0, 28.0, 28.0, 36.0, 14.0, 14.0),
                "sera" => (32.0, 32.0, 0.0, 0.0, 40.0, 14.0, 12.0),
                "rhea" => (20.0, 20.0, 24.0, 16.0, 32.0, 14.0, 14.0),
                _ => (16.0, 16.0, 10.0, 10.0, 32.0, 14.0, 14.0),
            };
        Self {
            padding,
            gap,
            card_radius,
            button_radius,
            button_height,
            body_size,
            button_size,
        }
    }
}

pub(super) fn settings_icon(library: &str) -> CanvasView {
    let (path, stroke, scale) = match library {
        "hugeicons" => (
            include_str!("../../assets/create-icons/hugeicons.path"),
            1.5,
            1.0,
        ),
        "tabler" => (
            include_str!("../../assets/create-icons/tabler.path"),
            2.0,
            1.0,
        ),
        "phosphor" => (
            include_str!("../../assets/create-icons/phosphor.path"),
            0.0,
            24.0 / 256.0,
        ),
        "remixicon" => (
            include_str!("../../assets/create-icons/remixicon.path"),
            0.0,
            1.0,
        ),
        _ => (
            include_str!("../../assets/create-icons/lucide.path"),
            2.0,
            1.0,
        ),
    };
    let painter = Painter::new().scale(scale, scale);
    let painter = if stroke > 0.0 {
        painter
            .stroke_style_from_view(SvgPaint::CurrentColor)
            .line_width(stroke)
            .line_cap(LineCap::Round)
            .line_join(LineJoin::Round)
            .stroke_svg(path)
    } else {
        painter
            .fill_style_from_view(SvgPaint::CurrentColor)
            .fill_svg(path)
    };
    canvas(painter).size(px(24.0)).flex_shrink_0()
}
