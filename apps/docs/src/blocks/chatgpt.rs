//! Local, anonymized mobile navigation sample. No account or network access.
use super::*;
use nsh_core::element::palette;
use nsh_core::{
    SvgPaint,
    canvas::{LineCap, LineJoin},
    element::StyleRefinement,
};

// Match the reference app's action and anonymized profile swatches.
const CHAT_ACTION: Rgba = rgb(0x2782ff);
const PROFILE_FILL: Rgba = rgb(0x95a6a6);

const TOOLS: [(&str, &str, &str); 7] = [
    (
        "示例空间",
        "M2 8a6 6 0 1 0 12 0 6 6 0 1 0-12 0M5 7h.2M11 7h.2M6 10q2 2 4 0",
        "这里是本地演示空间。",
    ),
    (
        "定时任务",
        "M1.5 8a6.5 6.5 0 1 0 13 0 6.5 6.5 0 1 0-13 0M8 4v4l-2 2",
        "今天没有待办任务。",
    ),
    (
        "资料空间",
        "M3 4l7-2 3 10-7 2zM4 6L1 7l2 7 3-1M11 4l4 1-1 6",
        "这里可以整理示例资料。",
    ),
    (
        "自定义",
        "M1 5h8M13 5h2M1 11h2M7 11h8M9 5a2 2 0 1 0 4 0 2 2 0 1 0-4 0M3 11a2 2 0 1 0 4 0 2 2 0 1 0-4 0",
        "你希望回复更简短，还是更详细？",
    ),
    (
        "Codex",
        "M3 5Q4 1 8 2Q12 1 13 5Q16 8 13 11Q12 15 8 14Q4 15 3 11Q0 8 3 5ZM5 6l2 2-2 2M9 10h2",
        "可以从一个简单的计时器开始。",
    ),
    (
        "探索",
        "M1 4a2.5 2.5 0 1 0 5 0 2.5 2.5 0 1 0-5 0M10 4a2.5 2.5 0 1 0 5 0 2.5 2.5 0 1 0-5 0M1 12a2.5 2.5 0 1 0 5 0 2.5 2.5 0 1 0-5 0M10 12a2.5 2.5 0 1 0 5 0 2.5 2.5 0 1 0-5 0",
        "试试规划一次短途旅行。",
    ),
    (
        "财务",
        "M1 8a7 7 0 1 0 14 0 7 7 0 1 0-14 0M10 5H7a1.5 1.5 0 0 0 0 3h2a1.5 1.5 0 0 1 0 3H6M8 3v2M8 11v2",
        "本月的示例预算按类别汇总。",
    ),
];
const TOPICS: [&str; 8] = [
    "整理本周阅读清单和摘要",
    "周末旅行计划",
    "设计一张活动海报",
    "评估两种通勤路线",
    "检查示例订单状态",
    "制定晨间锻炼计划",
    "准备一份采购清单",
    "整理书房",
];

pub(super) fn samples() -> (Thread, Vec<Thread>) {
    let mut threads = TOPICS
        .iter()
        .enumerate()
        .map(|(id, title)| {
            Thread::sample(
                id,
                title,
                &[
                    (false, title),
                    (
                        true,
                        "可以先整理目标，再按时间安排具体步骤。你想先从哪一项开始？",
                    ),
                ],
            )
        })
        .collect::<Vec<_>>();
    threads.extend(
        TOOLS
            .iter()
            .enumerate()
            .map(|(i, (label, _, body))| Thread::sample(TOPICS.len() + i, label, &[(true, body)])),
    );
    (threads[1], threads)
}

fn glyph(path: &'static str) -> CanvasView {
    canvas(
        Painter::new()
            .scale(1.4, 1.4)
            .stroke_style_from_view(SvgPaint::CurrentColor)
            .line_width(1.3)
            .line_cap(LineCap::Round)
            .line_join(LineJoin::Round)
            .stroke_svg(path),
    )
    .size(px(23.))
}
fn top() -> Points {
    px(safe_area()
        .top
        .0
        .max(if window().height.0 >= 800. { 56. } else { 12. }))
}
fn bottom() -> Points {
    px(safe_area()
        .bottom
        .0
        .max(if window().height.0 >= 800. { 38. } else { 12. }))
}
fn row_style(s: StyleRefinement) -> StyleRefinement {
    s.h(px(43.))
        .flex_shrink_0()
        .flex_row()
        .items_center()
        .px(px(22.))
        .gap_3()
        .rounded(px(11.))
}

fn tool(chat: Chat, index: usize) -> View {
    let (label, path, _) = TOOLS[index];
    view()
        .style_with(row_style)
        .role(AccessibilityRole::Button)
        .label(label)
        .cursor_pointer()
        .on_press(move || {
            if let Some(thread) = chat
                .threads
                .with_untracked(|rows| rows.iter().find(|t| t.id == TOPICS.len() + index).copied())
            {
                chat.select(thread);
            }
        })
        .active(|s| s.bg(tint()))
        .focus_visible(|s| s.bg(tint()))
        .child(glyph(path).when(index == 0, |v| v.text_color(accent())))
        .child(
            text(label)
                .text_size(px(16.))
                .font_weight(FontWeight::MEDIUM),
        )
}

pub(super) fn drawer(chat: Chat) -> View {
    let search = signal(false);
    let query = signal(String::new());
    let field = element_ref();
    let open = chat.history_open;
    let visible = computed(move || {
        let q = query.get().to_lowercase();
        chat.threads.with(|threads| {
            threads
                .iter()
                .copied()
                .filter(|t| {
                    !(TOPICS.len()..TOPICS.len() + TOOLS.len()).contains(&t.id)
                        && t.title.with(|title| title.to_lowercase().contains(&q))
                })
                .collect::<Vec<_>>()
        })
    });
    view()
        .absolute()
        .left_0()
        .top_0()
        .bottom_0()
        .w(|| px(history_width(true)))
        .pt(top)
        .test_id("chat-history-underlay")
        .role(AccessibilityRole::Dialog)
        .label("聊天导航")
        .accessibility_elements_hidden(move || !open.get())
        .bg(history_color())
        .child(
            view()
                .flex_row()
                .items_center()
                .justify_between()
                .h(px(52.))
                .pl(px(32.))
                .pr(px(22.))
                .child(
                    text("ChatGPT")
                        .font_weight(FontWeight::SEMIBOLD)
                        .text_size(px(21.)),
                )
                .child(
                    view()
                        .size(px(44.))
                        .items_center()
                        .justify_center()
                        .role(AccessibilityRole::Button)
                        .label("搜索")
                        .cursor_pointer()
                        .child(glyph(SEARCH_ICON))
                        .on_press(move || {
                            search.update(|s| *s = !*s);
                            query.set(String::new());
                            if search.get_untracked() {
                                spawn(async move {
                                    next_frame().await;
                                    field.focus();
                                });
                            }
                        }),
                ),
        )
        .child(when(search, move || {
            input()
                .element_ref(&field)
                .label("搜索聊天")
                .placeholder("搜索聊天")
                .mx_4()
                .h(px(44.))
                .value(move || query.get())
                .on_change(move |s: &str| query.set(s.to_owned()))
        }))
        .child(
            scroll().flex_1().min_h(px(0.)).scrollbar(false).child(
                view()
                    .px(px(10.))
                    .pt_1()
                    .pb(|| bottom() + px(62.))
                    .gap_1()
                    .child(when(
                        move || !search.get(),
                        move || {
                            let mut list = view().gap_1();
                            for i in 0..6 {
                                list = list.child(tool(chat, i));
                            }
                            list.child(
                                text("置顶")
                                    .font_weight(FontWeight::MEDIUM)
                                    .text_base()
                                    .pl(px(22.))
                                    .mt_6()
                                    .mb_2(),
                            )
                            .child(tool(chat, 6))
                            .child(
                                view()
                                    .mx(px(22.))
                                    .mt_5()
                                    .mb_5()
                                    .h(px(1.))
                                    .bg(|| theme().border),
                            )
                        },
                    ))
                    .child(when(
                        move || visible.with(Vec::is_empty),
                        || text("没有匹配的聊天").text_sm().px_5(),
                    ))
                    .child(each(
                        visible,
                        |t| t.id,
                        move |row, _| {
                            let thread = row.get_untracked();
                            let selected = move || chat.active.get().id == thread.id;
                            view()
                                .style_with(row_style)
                                .role(AccessibilityRole::Button)
                                .label(move || SharedString::from(thread.title.get()))
                                .cursor_pointer()
                                .active(|s| s.bg(tint()))
                                .focus_visible(|s| s.bg(tint()))
                                .style_when(selected, |s| s.bg(tint()))
                                .on_press(move || chat.select(thread))
                                .child(
                                    text(move || SharedString::from(thread.title.get()))
                                        .text_size(px(16.))
                                        .truncate()
                                        .flex_1(),
                                )
                        },
                    )),
            ),
        )
        // Fade scrolling rows behind the floating controls without intercepting swipes.
        .child(
            view()
                .absolute()
                .bottom_0()
                .left_0()
                .right_0()
                .h(|| bottom() + px(53.))
                .pointer_events(PointerEvents::None)
                .bg_linear_to_b()
                .gradient_from(history_color().opacity(0.0))
                .gradient_to(history_color())
                .gradient_to_position(percentage(0.66)),
        )
        .child(
            view()
                .absolute()
                .bottom(bottom)
                .left(px(37.))
                .right(px(24.))
                .flex_row()
                .justify_between()
                .items_center()
                .child(
                    view()
                        .role(AccessibilityRole::Button)
                        .label("聊天")
                        .test_id("app-new-chat")
                        .cursor_pointer()
                        .flex_row()
                        .items_center()
                        .justify_center()
                        .gap_2()
                        .w(px(106.))
                        .h(px(46.))
                        .rounded(px(23.))
                        .bg(CHAT_ACTION)
                        .text_color(palette::WHITE)
                        .shadow_lg()
                        .on_press(move || chat.new_thread())
                        .child(glyph(EDIT_ICON))
                        .child(text("聊天").text_base().font_weight(FontWeight::MEDIUM)),
                )
                .child(
                    view()
                        .size(px(46.))
                        .rounded(px(23.))
                        .bg(canvas_color())
                        .shadow_lg()
                        .items_center()
                        .justify_center()
                        .child(
                            view()
                                .size(px(32.))
                                .rounded(px(16.))
                                .bg(PROFILE_FILL)
                                .items_center()
                                .justify_center()
                                .child(text("AB").text_xs().text_color(palette::WHITE)),
                        ),
                ),
        )
}

pub(super) fn header(chat: Chat, back: impl Fn() + 'static) -> View {
    view()
        .pt(top)
        .flex_row()
        .items_center()
        .px_2()
        .gap_1()
        .flex_shrink_0()
        .child(
            icon_action("打开导航", MENU_ICON)
                .on_press(move || chat.history_open.set(true))
                .element_ref(&chat.history_trigger)
                .size(px(44.)),
        )
        .child(
            view()
                .min_w(px(0.))
                .flex_1()
                .child(
                    text(move || SharedString::from(chat.active.get().title.get()))
                        .font_weight(FontWeight::MEDIUM)
                        .truncate(),
                )
                .child(
                    text("本地示例")
                        .text_xs()
                        .text_color(|| theme().muted_foreground),
                ),
        )
        .child(action("Blocks").on_press(back))
}
