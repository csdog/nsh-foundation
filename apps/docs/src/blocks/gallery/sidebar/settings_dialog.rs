use components::button::{Button, ButtonSize, ButtonVariant, button};
use nsh_core::{
    AccessibilityCurrent,
    element::{StyleRefinement, reactive::Owner},
    keyboard::KeyCapture,
    keymap::Keystroke,
    prelude::*,
};

use super::{GEIST, background, foreground, muted, toolbar_icon};

const DEFAULT_SECTION: &str = "Messages & media";
const CLOSE: &str = "M6 6l12 12M18 6 6 18";
const CHEVRON: &str = "m9 18 6-6-6-6";

fn panel_style(style: StyleRefinement) -> StyleRefinement {
    style
        .rounded(px(10.0))
        .border(px(1.0))
        .border_color(AdaptiveColor::new(rgb(0xe5e5e5), rgb(0x232323)))
        .bg(background())
        .shadow_lg()
        .overflow_hidden()
}

fn navigation(section: Signal<&'static str>) -> View {
    view()
        .role(AccessibilityRole::Navigation)
        .label("Settings sections")
        .w(px(256.0))
        .flex_shrink_0()
        .min_h(px(0.0))
        .bg(AdaptiveColor::new(rgb(0xfafafa), rgb(0x171717)))
        .child(
            scroll()
                .flex_1()
                .min_h(px(0.0))
                .child(view().p_2().gap_1().children(SETTINGS.map(|(label, icon)| {
                    let selected = move || section.get() == label;
                    button()
                        .accessibility_label(label)
                        .variant(ButtonVariant::Ghost)
                        .radius(8.0)
                        .icon_start(toolbar_icon(icon))
                        .child(text(label).text_sm().line_height(px(20.0)).truncate())
                        .style_with(move |style| {
                            style
                                .px_2()
                                .gap_2()
                                .justify_start()
                                .border(px(0.0))
                                .text_color(foreground())
                                .bg(move || {
                                    if selected() {
                                        AdaptiveColor::new(rgb(0xf5f5f5), rgb(0x262626))
                                    } else {
                                        AdaptiveColor::TRANSPARENT
                                    }
                                })
                        })
                        .on_press(move || section.set(label))
                        .accessibility_state(move || AccessibilityState {
                            current: selected().then_some(AccessibilityCurrent::Page),
                            ..Default::default()
                        })
                }))),
        )
}

pub(in crate::blocks::gallery) fn preview(
    width: impl Fn() -> f32 + Copy + 'static,
    height: impl Fn() -> f32 + Copy + 'static,
) -> View {
    let open = signal(true);
    let section = signal(DEFAULT_SECTION);
    let trigger = element_ref();
    let close = element_ref();
    let owner = Owner::current();
    let focus = move |target: ElementRef| {
        owner.run(|| {
            spawn(async move {
                next_frame().await;
                target.focus();
            });
        });
    };
    let dismiss = move || {
        open.set(false);
        focus(trigger);
    };
    let compact = move || width() < 768.0;
    let panel_width = move || {
        let max = if width() >= 1024.0 { 800.0 } else { 700.0 };
        px((width() - 32.0).clamp(0.0, max))
    };
    let panel_height = move || {
        px(if compact() {
            height() + 2.0
        } else {
            height().min(500.0)
        })
    };

    view()
        .test_id("blocks-settings-fixture")
        .w_full()
        .h(move || px(height()))
        .relative()
        .overflow_hidden()
        .items_center()
        .justify_center()
        .bg(background())
        .font_family(GEIST)
        .text_color(foreground())
        .child(
            Button::new("Open Dialog")
                .size(ButtonSize::Small)
                .radius(8.0)
                .on_press(move || {
                    open.set(true);
                    focus(close);
                })
                .element_ref(&trigger)
                .focusable(move || !open.get())
                .accessibility_elements_hidden(open),
        )
        .child(when(open, move || {
            view()
                .absolute()
                .inset_0()
                .items_center()
                .justify_center()
                .child(
                    view()
                        .test_id("blocks-settings-backdrop")
                        .absolute()
                        .inset_0()
                        .bg(rgb(0x000000).opacity(0.5))
                        .on_press(dismiss)
                        .accessibility_elements_hidden(true),
                )
                .child(
                    view()
                        .test_id("blocks-settings-dialog")
                        .role(AccessibilityRole::Dialog)
                        .label("Settings")
                        .w(panel_width)
                        .h(panel_height)
                        .relative()
                        .flex_row()
                        .style_with(panel_style)
                        .capture_keys(KeyCapture::keys(Keystroke::parse("escape", os())))
                        .on_key_down(move |event: &KeyEvent| {
                            if event.key.as_ref() == "Escape" {
                                dismiss();
                            }
                        })
                        .child(when(move || !compact(), move || navigation(section)))
                        .child(
                            view()
                                .flex_1()
                                .min_w(px(0.0))
                                .h(move || px((height() - 2.0).clamp(0.0, 480.0)))
                                .child(
                                    view()
                                        .h(px(64.0))
                                        .flex_shrink_0()
                                        .flex_row()
                                        .items_center()
                                        .gap_2()
                                        .px_4()
                                        .child(when(
                                            move || !compact(),
                                            || {
                                                view()
                                                    .flex_row()
                                                    .items_center()
                                                    .gap_2()
                                                    .text_color(muted())
                                                    .child(text("Settings").text_sm())
                                                    .child(toolbar_icon(CHEVRON))
                                            },
                                        ))
                                        .child(
                                            text(move || section.get())
                                                .text_sm()
                                                .test_id("blocks-settings-section"),
                                        ),
                                )
                                .child(
                                    scroll()
                                        .test_id("blocks-settings-scroll")
                                        .flex_1()
                                        .min_h(px(0.0))
                                        .child(view().px_4().pb_4().gap_4().children((0..10).map(
                                            |_| {
                                                view()
                                                    .w_full()
                                                    .max_w(px(768.0))
                                                    .aspect_ratio(16.0 / 9.0)
                                                    .rounded(px(14.0))
                                                    .bg(AdaptiveColor::new(
                                                        rgb(0xfafafa),
                                                        rgb(0x181818),
                                                    ))
                                            },
                                        ))),
                                ),
                        )
                        .child(
                            button()
                                .accessibility_label("Close")
                                .variant(ButtonVariant::Ghost)
                                .radius(4.0)
                                .child(toolbar_icon(CLOSE))
                                .style_with(|style| {
                                    style
                                        .absolute()
                                        .top(px(8.0))
                                        .right(px(8.0))
                                        .size(px(32.0))
                                        .px_0()
                                        .text_color(foreground())
                                        .opacity(0.7)
                                })
                                .on_press(dismiss)
                                .element_ref(&close),
                        ),
                )
        }))
}
// Lucide icons. The distribution notice is in assets/create-icons/LICENSES.txt.
const SETTINGS: [(&str, &str); 12] = [
    (
        "Notifications",
        "M10.268 21a2 2 0 0 0 3.464 0 M3.262 15.326A1 1 0 0 0 4 17h16a1 1 0 0 0 .74-1.673C19.41 13.956 18 12.499 18 8A6 6 0 0 0 6 8c0 4.499-1.411 5.956-2.738 7.326",
    ),
    ("Navigation", "M4 5h16 M4 12h16 M4 19h16"),
    (
        "Home",
        "M15 21v-8a1 1 0 0 0-1-1h-4a1 1 0 0 0-1 1v8 M3 10a2 2 0 0 1 .709-1.528l7-6a2 2 0 0 1 2.582 0l7 6A2 2 0 0 1 21 10v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z",
    ),
    (
        "Appearance",
        "m14.622 17.897-10.68-2.913 M18.376 2.622a1 1 0 1 1 3.002 3.002L17.36 9.643a.5.5 0 0 0 0 .707l.944.944a2.41 2.41 0 0 1 0 3.408l-.944.944a.5.5 0 0 1-.707 0L8.354 7.348a.5.5 0 0 1 0-.707l.944-.944a2.41 2.41 0 0 1 3.408 0l.944.944a.5.5 0 0 0 .707 0z M9 8c-1.804 2.71-3.97 3.46-6.583 3.948a.507.507 0 0 0-.302.819l7.32 8.883a1 1 0 0 0 1.185.204C12.735 20.405 16 16.792 16 15",
    ),
    (
        "Messages & media",
        "M2.992 16.342a2 2 0 0 1 .094 1.167l-1.065 3.29a1 1 0 0 0 1.236 1.168l3.413-.998a2 2 0 0 1 1.099.092 10 10 0 1 0-4.777-4.719",
    ),
    (
        "Language & region",
        "M2 12a10 10 0 1 0 20 0a10 10 0 1 0 -20 0 M12 2a14.5 14.5 0 0 0 0 20 14.5 14.5 0 0 0 0-20 M2 12h20",
    ),
    (
        "Accessibility",
        "M10 8h.01 M12 12h.01 M14 8h.01 M16 12h.01 M18 8h.01 M6 8h.01 M7 16h10 M8 12h.01 M4 4h16a2 2 0 0 1 2 2v12a2 2 0 0 1 -2 2h-16a2 2 0 0 1 -2 -2v-12a2 2 0 0 1 2 -2z",
    ),
    ("Mark as read", "M20 6 9 17l-5-5"),
    (
        "Audio & video",
        "m16 13 5.223 3.482a.5.5 0 0 0 .777-.416V7.87a.5.5 0 0 0-.752-.432L16 10.5 M4 6h10a2 2 0 0 1 2 2v8a2 2 0 0 1 -2 2h-10a2 2 0 0 1 -2 -2v-8a2 2 0 0 1 2 -2z",
    ),
    (
        "Connected accounts",
        "m11 6 1.5-1.5a5 5 0 0 1 8.415 3.51A5 5 0 0 1 19.5 11.5L18 13 m13 18-1.5 1.5a5 5 0 0 1-8.415-3.51A5 5 0 0 1 4.5 12.5L6 11 m9 15 6-6",
    ),
    (
        "Privacy & visibility",
        "M5 11h14a2 2 0 0 1 2 2v7a2 2 0 0 1 -2 2h-14a2 2 0 0 1 -2 -2v-7a2 2 0 0 1 2 -2z M7 11V7a5 5 0 0 1 10 0v4",
    ),
    (
        "Advanced",
        "M9.671 4.136a2.34 2.34 0 0 1 4.659 0 2.34 2.34 0 0 0 3.319 1.915 2.34 2.34 0 0 1 2.33 4.033 2.34 2.34 0 0 0 0 3.831 2.34 2.34 0 0 1-2.33 4.033 2.34 2.34 0 0 0-3.319 1.915 2.34 2.34 0 0 1-4.659 0 2.34 2.34 0 0 0-3.32-1.915 2.34 2.34 0 0 1-2.33-4.033 2.34 2.34 0 0 0 0-3.831A2.34 2.34 0 0 1 6.35 6.051a2.34 2.34 0 0 0 3.319-1.915 M9 12a3 3 0 1 0 6 0a3 3 0 1 0 -6 0",
    ),
];
