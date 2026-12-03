//! App-owned timing for the opt-in mobile Sheet recording diagnostic.

use std::time::Duration;

use components::sheet::{Sheet, SheetContent, SheetHeader, SheetTitle, SheetTrigger};
use nsh_core::{element::StyleRefinement, prelude::*};

/// Drives a real Sheet for the manual mobile motion diagnostic.
#[component]
pub fn MobileSheetDiagnostic() -> impl IntoElement {
    let sheet = Sheet::new(signal(false));
    let phase = signal(0u8);
    let frame = signal(0u8);
    let panel_laid_out = signal(false);
    let owner = Owner::current();
    // Prime the diagnostic counter before the native press. It affects only
    // the marker's paint and stops after the real Sheet's closed tail starts.
    spawn(async move {
        let mut value = 0u8;
        loop {
            next_frame().await;
            value = value.wrapping_add(1);
            frame.set(value);
            if phase.get_untracked() == 3 {
                break;
            }
        }
    });
    effect(move || {
        if phase.get_untracked() != 0 || !sheet.open.get() {
            return;
        }
        phase.set(1);
        // The task outlives this effect's next run when it closes the Sheet.
        owner.run(|| {
            spawn(async move {
                let first = next_frame().await;
                let close_after = Duration::from_millis(700);
                loop {
                    let now = next_frame().await;
                    let elapsed = now.duration_since(first);
                    if elapsed >= close_after && phase.get_untracked() == 1 {
                        if !sheet.open.get_untracked() {
                            return;
                        }
                        phase.set(2);
                        sheet.close();
                    }
                    if elapsed >= Duration::from_millis(1700) && phase.get_untracked() == 2 {
                        phase.set(3);
                        return;
                    }
                }
            });
        });
    });

    let cells = (0..11).map(move |cell| {
        view().style_with(cell_style).bg(move || {
            let value = frame.get();
            let white = match cell {
                0 => false,
                1..=8 => value & (1 << (8 - cell)) != 0,
                9 => value.count_ones() % 2 == 1,
                _ => true,
            };
            if white { rgb(0xffffff) } else { rgb(0x000000) }
        })
    });
    view()
        .style_with(viewport_style)
        .test_id("sheet-diagnostic-viewport")
        .child(SheetTrigger::new(sheet, "Open Sheet").test_id("sheet-diagnostic-trigger"))
        .child(
            SheetContent::new(sheet, SheetHeader::new(SheetTitle::new("Edit profile"))).body(
                move || {
                    view().style_with(|style| style.h(px(24.0))).on_layout(
                        move |bounds: &Bounds<Points>| {
                            if sheet.open.get_untracked()
                                && bounds.size.width.0 > 0.0
                                && bounds.size.height.0 > 0.0
                            {
                                panel_laid_out.set(true);
                            }
                        },
                    )
                },
            ),
        )
        .child(
            view()
                .style_with(marker_style)
                .test_id("sheet-diagnostic-cadence")
                .children(cells),
        )
        .child(
            view()
                .style_with(phase_style)
                .test_id("sheet-diagnostic-marker")
                .bg(move || {
                    rgb(match phase.get() {
                        0 => 0x737373,
                        1 => 0xfacc15,
                        2 => 0x2563eb,
                        _ => 0x15803d,
                    })
                }),
        )
        .child(text(move || match phase.get() {
            0 => "Ready",
            1 => "Opening requested",
            2 => "Closing requested",
            _ if panel_laid_out.get() => "Cycle completed after panel layout",
            _ => "Sheet panel layout was not observed",
        }))
}

fn viewport_style(style: StyleRefinement) -> StyleRefinement {
    style
        .flex_1()
        .items_center()
        .justify_center()
        .gap_3()
        .bg(rgb(0xf5f5f5))
}

fn marker_style(style: StyleRefinement) -> StyleRefinement {
    style.absolute().left(px(12.0)).top(px(96.0)).flex_col()
}

fn cell_style(style: StyleRefinement) -> StyleRefinement {
    style.w(px(24.0)).h(px(18.0)).flex_shrink_0()
}

fn phase_style(style: StyleRefinement) -> StyleRefinement {
    style
        .absolute()
        .left(px(12.0))
        .top(px(56.0))
        .w(px(24.0))
        .h(px(24.0))
}
