pub(crate) mod gallery;

use std::time::Duration;

use components::{
    button::{Button, ButtonSize, ButtonVariant},
    input::input,
    popover::{Popover, PopoverContent, PopoverTrigger},
};
use nsh_base::{PopoverEvent, popover, theme};

use crate::examples::toggle_examples::icon;
use nsh_core::{
    SubmitBehavior,
    element::{input as native_input, set_clipboard_text},
    file_dialog::FileFilter,
    keymap::When,
    picker::FilePickRequest,
    prelude::*,
};

const FILE_LIMIT: usize = 8;
const SAMPLE_TITLE: &str = "Mobile layout review";

const SAMPLE_REVIEW: &[(bool, &str)] = &[
    (false, "Can you review the mobile chat layout?"),
    (true, "I’d start with the conversation, then check how the history panel and attachment menu behave around it.

Keep the transcript in its own scroll area so the top bar and composer stay in place. On a narrow screen, a short message should size to its text, while a longer one wraps before it reaches the left margin."),
    (false, "Focus on moving between chats and returning to where I was."),
    (true, "The history panel should reveal the list by moving the conversation aside. Selecting a thread should bring the conversation back into view.

Give the list room to scroll independently, and keep the New chat action at the bottom. This way the action remains reachable even when the list grows."),
    (false, "What should we check for attachments?"),
    (true, "Open the attachment menu from the composer, then choose a photo or a file. Each selected item should be visible before sending and removable on its own.

Also try a short swipe from the left edge. The conversation should follow your finger and return to its starting position when you release early."),
];

const OTHER_SAMPLES: &[(&str, &str, &str)] = &[
    (
        "Release notes",
        "Draft a short release note for this iteration.",
        "This release adds mobile history gestures. Open history by swiping in from the left edge, and close it by swiping the exposed conversation back.",
    ),
    (
        "Attachment flow",
        "What happens when I attach a file?",
        "Relay displays the file name and size in the draft. You can remove the item before sending. The demo keeps file information in this session.",
    ),
    (
        "Keyboard navigation",
        "Which keyboard shortcuts can I try?",
        "Use Enter to send and Shift+Enter for a new line. Press Escape to close chat history or the attachment menu.",
    ),
    (
        "Conversation search",
        "How do I find an earlier conversation?",
        "Open history and use its search field. Type part of a conversation title to filter the list, then select a result to return to that conversation.",
    ),
    (
        "Motion settings",
        "What changes with reduced motion enabled?",
        "Menu open and close states switch immediately. During a direct swipe, the conversation still follows your finger.",
    ),
    (
        "Responsive preview",
        "What should I test at a narrow width?",
        "Open a long conversation, add an attachment, and scroll the history. Make sure the composer stays within the viewport and the touch targets stay reachable.",
    ),
    (
        "Next iteration",
        "Summarize the next design checks.",
        "Review long titles, multiline messages, and the keyboard-open layout. Check focus after closing a menu and revisit both light and dark appearances.",
    ),
];

fn ink() -> AdaptiveColor {
    AdaptiveColor::new(rgb(0x171717), rgb(0xf2f2f2))
}

fn canvas_color() -> AdaptiveColor {
    AdaptiveColor::new(rgb(0xffffff), rgb(0x171717))
}

fn accent() -> AdaptiveColor {
    AdaptiveColor::new(rgb(0x2855c9), rgb(0xa7baff))
}

fn tint() -> AdaptiveColor {
    AdaptiveColor::new(rgb(0xefefef), rgb(0x2d2d2d))
}

fn history_color() -> AdaptiveColor {
    AdaptiveColor::new(rgb(0xf8f8f8), rgb(0x212121))
}

const MENU_ICON: &str = "M2.5 5h11M2.5 10.5h7";
const EDIT_ICON: &str = "M7 3H4a1.5 1.5 0 0 0-1.5 1.5V12A1.5 1.5 0 0 0 4 13.5h7.5A1.5 1.5 0 0 0 13 12v-3M7 10l.4-2.6L12 2.8a1.2 1.2 0 0 1 1.7 1.7L9.1 9.2 7 10Z";
const MORE_ICON: &str = "M3 8h.1M8 8h.1M13 8h.1";
const SEARCH_ICON: &str = "M10.8 10.8l2.7 2.7M12 7.2a4.8 4.8 0 1 1-9.6 0 4.8 4.8 0 0 1 9.6 0Z";
const PLUS_ICON: &str = "M8 2.5v11M2.5 8h11";
const SEND_ICON: &str = "M8 13.5v-11m-4.5 4.6L8 2.5l4.5 4.6";
const STOP_ICON: &str = "M5 5h6v6H5Z";
const COPY_ICON: &str = "M5.5 5V3.5A1.5 1.5 0 0 1 7 2h5.5A1.5 1.5 0 0 1 14 3.5V9a1.5 1.5 0 0 1-1.5 1.5H11M3.5 5.5H9A1.5 1.5 0 0 1 10.5 7v5.5A1.5 1.5 0 0 1 9 14H3.5A1.5 1.5 0 0 1 2 12.5V7a1.5 1.5 0 0 1 1.5-1.5Z";
const CHECK_ICON: &str = "m3.5 8 3 3 6-6";
const PHOTO_ICON: &str = "M4 2.5h8A1.5 1.5 0 0 1 13.5 4v8a1.5 1.5 0 0 1-1.5 1.5H4A1.5 1.5 0 0 1 2.5 12V4A1.5 1.5 0 0 1 4 2.5ZM2.8 11l3.5-3.5 4 4 1.5-1.5 1.5 1.5M10 5.7h.1";
const FILE_ICON: &str =
    "M4 2.5h5l3 3V12A1.5 1.5 0 0 1 10.5 13.5h-5A1.5 1.5 0 0 1 4 12v-9.5Zm5 0v3h3M6.5 8h3m-3 2.5h3";
const CLOSE_ICON: &str = "m4 4 8 8m0-8-8 8";

#[derive(Clone, PartialEq)]
struct Attachment {
    id: usize,
    name: String,
    bytes: u64,
}

#[derive(Clone, PartialEq)]
struct Message {
    id: usize,
    local_reply: bool,
    text: String,
    attachments: Vec<Attachment>,
}

#[derive(Clone, Copy, PartialEq)]
struct Thread {
    id: usize,
    title: Signal<String>,
    draft: Signal<String>,
    attachments: Signal<Vec<Attachment>>,
    messages: Signal<Vec<Message>>,
    pending: Signal<Option<usize>>,
}

impl Thread {
    fn new(id: usize) -> Self {
        Self {
            id,
            title: signal("New chat".to_owned()),
            draft: signal(String::new()),
            attachments: signal(Vec::new()),
            messages: signal(Vec::new()),
            pending: signal(None),
        }
    }

    fn sample(id: usize, title: &str, turns: &[(bool, &str)]) -> Self {
        let thread = Self::new(id);
        thread.title.set(title.into());
        thread.messages.set(
            turns
                .iter()
                .enumerate()
                .map(|(id, &(local_reply, text))| Message {
                    id,
                    local_reply,
                    text: text.into(),
                    attachments: Vec::new(),
                })
                .collect(),
        );
        thread
    }

    fn can_send(self) -> bool {
        self.draft.with(|draft| !draft.trim().is_empty())
            || self.attachments.with(|files| !files.is_empty())
    }

    fn send(self) {
        if self.pending.get_untracked().is_some() || !untracked(|| self.can_send()) {
            return;
        }
        let content = self.draft.get_untracked();
        let attachments = self.attachments.get_untracked();
        self.draft.set(String::new());
        self.attachments.set(Vec::new());
        let count = attachments.len();
        if self.messages.with_untracked(Vec::is_empty) {
            let title = content.trim().chars().take(42).collect::<String>();
            self.title.set(if title.is_empty() {
                attachments[0].name.clone()
            } else {
                title
            });
        }
        let id = self.messages.with_untracked(Vec::len);
        self.messages.update(|messages| {
            messages.push(Message {
                id,
                local_reply: false,
                text: content.trim().into(),
                attachments,
            });
        });
        self.pending.set(Some(id));
        spawn(async move {
            timer(Duration::from_millis(650)).await;
            if self.pending.get_untracked() != Some(id) {
                return;
            }
            let text = match count {
                0 => "Message received. This is a local chat demo.".into(),
                1 => {
                    "Message received with one attachment. Its contents stay on your device.".into()
                }
                count => format!(
                    "Message received with {count} attachments. Their contents stay on your device."
                ),
            };
            self.messages.update(|messages| {
                messages.push(Message {
                    id: id + 1,
                    local_reply: true,
                    text,
                    attachments: Vec::new(),
                });
            });
            self.pending.set(None);
        });
    }
}

#[derive(Clone, Copy)]
struct Chat {
    owner: Owner,
    threads: Signal<Vec<Thread>>,
    active: Signal<Thread>,
    history_open: Signal<bool>,
    history_trigger: ElementRef,
    picker_open: Signal<bool>,
    next_file: Stored<usize>,
    transcript: ElementRef,
    editor: ElementRef,
}

impl Chat {
    fn new() -> Self {
        let initial = Thread::sample(0, SAMPLE_TITLE, SAMPLE_REVIEW);
        let threads = std::iter::once(initial)
            .chain(
                OTHER_SAMPLES
                    .iter()
                    .enumerate()
                    .map(|(index, &(title, prompt, reply))| {
                        Thread::sample(index + 1, title, &[(false, prompt), (true, reply)])
                    }),
            )
            .collect();
        Self {
            owner: Owner::current(),
            threads: signal(threads),
            active: signal(initial),
            history_open: signal(false),
            history_trigger: element_ref(),
            picker_open: signal(false),
            next_file: stored(0),
            transcript: element_ref(),
            editor: element_ref(),
        }
    }

    fn select(self, thread: Thread) {
        self.active.set(thread);
        self.close_history();
    }

    fn close_history(self) -> bool {
        if !self.history_open.get_untracked() {
            return false;
        }
        self.history_open.set(false);
        self.owner.run(|| {
            spawn(async move {
                next_frame().await;
                if !self.history_open.get_untracked() && !desktop() {
                    self.history_trigger.focus();
                }
            });
        });
        true
    }

    fn new_thread(self) {
        let current = self.active.get_untracked();
        if !current.messages.with_untracked(Vec::is_empty) || untracked(|| current.can_send()) {
            let id = self.threads.with_untracked(Vec::len);
            let thread = self.owner.run(|| Thread::new(id));
            self.threads.update(|threads| threads.insert(0, thread));
            self.select(thread);
        } else {
            self.close_history();
        }
        if untracked(desktop) {
            self.editor.focus();
        }
    }

    fn send(self) {
        let thread = self.active.get_untracked();
        self.owner.run(|| thread.send());
    }

    fn pick(self, photos: bool) {
        if self.picker_open.get_untracked() {
            return;
        }
        let thread = self.active.get_untracked();
        let slots = FILE_LIMIT.saturating_sub(thread.attachments.with_untracked(Vec::len));
        if slots == 0 {
            return;
        }
        self.picker_open.set(true);
        let request = FilePickRequest::new(true, slots as u32).max_size(0);
        let request = if photos {
            request.filter(FileFilter::new(
                "Images",
                ["jpg", "jpeg", "png", "gif", "webp", "heic", "heif", "avif"],
            ))
        } else {
            request
        };
        let pending = pick_files(request);
        spawn(async move {
            let files = pending.await;
            self.picker_open.set(false);
            if files.is_empty() {
                return;
            }
            thread.attachments.update(|attachments| {
                for file in files.into_iter().take(FILE_LIMIT - attachments.len()) {
                    let id = self.next_file.with(|next| {
                        *next += 1;
                        *next
                    });
                    attachments.push(Attachment {
                        id,
                        name: file.name,
                        bytes: file.len,
                    });
                }
            });
        });
    }
}

fn desktop() -> bool {
    window().width.0 >= 840.0
}

fn history_width() -> f32 {
    let width = window().width.0;
    (width * 0.78).min((width - 56.0).max(0.0))
}

fn history_pan(
    surface: View,
    chat: Chat,
    dragging: Signal<bool>,
    offset: &AnimatedValue,
    from_open: bool,
) -> View {
    surface
        .pan_values(Some(offset), None)
        .on_pan_start(move |_: &PanEvent| dragging.set(true))
        .on_pan_end(move |event: &PanEvent| {
            let direction = if from_open { -1.0 } else { 1.0 };
            let distance = event.translation.x.0 * direction;
            let velocity = event.velocity_x * direction;
            let commits =
                distance >= history_width() * 0.36 || (distance >= 18.0 && velocity >= 650.0);
            if !event.cancelled && commits {
                if from_open {
                    chat.close_history();
                } else {
                    chat.history_open.set(true);
                }
            }
            dragging.set(false);
        })
}

fn mobile_history(chat: Chat) -> View {
    on_key_with(
        "escape",
        KeyOptions {
            when: When::Always,
            for_focus: true,
            ..Default::default()
        },
        move |_| {
            chat.close_history();
        },
    );
    let open = chat.history_open;
    let search_toggle = element_ref();
    let search_field = element_ref();
    let searching = signal(false);
    effect(move || {
        if open.get() {
            spawn(async move {
                next_frame().await;
                if open.get_untracked() {
                    search_toggle.focus();
                }
            });
        }
    });
    view()
        .absolute()
        .top_0()
        .bottom_0()
        .left_0()
        .w(|| px(history_width()))
        .pt(|| safe_area().top + px(6.0))
        .pb(|| safe_area().bottom)
        .bg(history_color())
        .role(AccessibilityRole::Dialog)
        .label("Conversations")
        .accessibility_elements_hidden(move || !open.get())
        .test_id("chat-history-underlay")
        .child(
            view()
                .flex_row()
                .items_center()
                .justify_between()
                .px_4()
                .pt_3()
                .pb_2()
                .child(
                    text("Relay")
                        .text_xl()
                        .text_color(ink())
                        .font_weight(FontWeight::BOLD),
                )
                .child(
                    icon_action("Search history", SEARCH_ICON)
                        .on_press(move || {
                            searching.update(|open| *open = !*open);
                            if searching.get_untracked() {
                                spawn(async move {
                                    next_frame().await;
                                    search_field.focus();
                                });
                            }
                        })
                        .size(px(44.0))
                        .element_ref(&search_toggle)
                        .accessibility_state(move || AccessibilityState {
                            expanded: Some(searching.get()),
                            ..Default::default()
                        }),
                ),
        )
        .child(history(chat, Some((searching, search_field))))
}

pub(crate) fn page(go_components: impl Fn() + 'static, toggle_theme: impl Fn() + 'static) -> View {
    let chat = Chat::new();
    let revealing_history = computed(move || !desktop() && chat.history_open.get());
    let history_mounted = signal(false);
    let dragging_history = signal(false);
    let chat_offset = animated_value(0.0);
    let viewport_limit = animated_value(1.0);
    let layout_offset = animated_value(0.0);
    let translation = chat_offset
        .div(&viewport_limit)
        .interpolate(&[0.0, 1.0], &[0.0, 1.0])
        .mul(&viewport_limit)
        .sub(&layout_offset);
    let static_offset = move || {
        px(if revealing_history.get() && reduce_motion() {
            history_width()
        } else {
            0.0
        })
    };
    effect(move || {
        let open = revealing_history.get();
        let dragging = dragging_history.get();
        let width = history_width();
        let offset = if open { width } else { 0.0 };
        let reduced = reduce_motion();
        viewport_limit.set(width.max(1.0));
        // Keep the static hit area at its logical location in reduced motion.
        layout_offset.set(if reduced { offset } else { 0.0 });
        if desktop() {
            chat_offset.set(0.0);
            history_mounted.set(false);
            chat.history_open.set(false);
            dragging_history.set(false);
            return;
        }
        if open || dragging {
            history_mounted.set(true);
        }
        if dragging {
            return;
        }
        if reduced {
            chat_offset.set(offset);
            history_mounted.set(open);
        } else {
            let transition =
                chat_offset.timing(offset, 260.0, Easing::Bezier(0.25, 0.8, 0.25, 1.0));
            if !open {
                spawn(async move {
                    if transition.await
                        && !revealing_history.get_untracked()
                        && !dragging_history.get_untracked()
                    {
                        history_mounted.set(false);
                    }
                });
            }
        }
    });
    on_back_press(move || chat.close_history());
    let messages = computed(move || {
        let thread = chat.active.get();
        (thread.id, thread.messages.get())
    });

    let empty = computed(move || messages.with(|(_, list)| list.is_empty()));
    let away_from_latest = signal(false);
    let previous_thread = stored(None);
    let scroll_to_latest = move |animated: bool| {
        chat.transcript
            .scroll_to(point(px(0.0), px(f32::MAX)), animated && !reduce_motion());
    };
    effect(move || {
        let (thread, len) = messages.with(|(thread, list)| (*thread, list.len()));
        let changed_thread = previous_thread.replace(Some(thread)) != Some(thread);
        if !changed_thread && away_from_latest.get_untracked() {
            return;
        }
        if changed_thread {
            away_from_latest.set(false);
        }
        spawn(async move {
            next_frame().await;
            if messages.with_untracked(|(current, list)| *current == thread && list.len() == len) {
                scroll_to_latest(false);
            }
        });
    });

    view()
        .test_id("blocks-chat")
        .flex_1()
        .min_h(px(0.0))
        .relative()
        .overflow_hidden()
        .bg(history_color())
        .text_color(ink())
        .child(when(history_mounted, move || mobile_history(chat)))
        .child(
            view()
                .flex_row()
                .flex_1()
                .min_h(px(0.0))
                .pointer_events(PointerEvents::BoxNone)
                .child(when(desktop, move || {
                    view()
                        .test_id("desktop-chat-history")
                        .w(px(244.0))
                        .flex_shrink_0()
                        .border_r(px(1.0))
                        .border_color(|| theme().border)
                        .bg(history_color())
                        .child(
                            text("Relay")
                                .px_5()
                                .pt_5()
                                .pb_2()
                                .text_lg()
                                .text_color(accent())
                                .font_weight(FontWeight::BOLD),
                        )
                        .child(history(chat, None))
                }))
                .child(
                    view()
                        .flex_1()
                        .min_w(px(0.0))
                        .min_h(px(0.0))
                        .test_id("chat-main-surface")
                        .relative()
                        .left(static_offset)
                        .bind_translate_x(&translation)
                        .bg(canvas_color())
                        .style_when(history_mounted, |style| {
                            style.rounded_l(px(22.0)).shadow_xl().overflow_hidden()
                        })
                        .pointer_events(move || {
                            if revealing_history.get() {
                                PointerEvents::None
                            } else {
                                PointerEvents::Auto
                            }
                        })
                        .accessibility_elements_hidden(revealing_history)
                        .child(header(chat, go_components, toggle_theme))
                        .child(
                            view()
                                .relative()
                                .flex_1()
                                .min_h(px(0.0))
                                .child(
                                    scroll()
                                        .flex_1()
                                        .min_h(px(0.0))
                                        .min_w(px(0.0))
                                        .element_ref(&chat.transcript)
                                        .test_id("chat-transcript")
                                        .on_scroll(move |event: &ScrollEvent| {
                                            away_from_latest.set(
                                                event.content_size.height.0
                                                    - event.size.height.0
                                                    - event.offset.y.0
                                                    > 72.0,
                                            );
                                        })
                                        .child(
                                            view()
                                                .w_full()
                                                .max_w(px(780.0))
                                                .self_center()
                                                .px_4()
                                                .pt_5()
                                                .pb_5()
                                                .gap_5()
                                                .child(each(
                                                    move || {
                                                        messages.with(|(thread, items)| {
                                                            items
                                                                .iter()
                                                                .cloned()
                                                                .map(|message| (*thread, message))
                                                                .collect::<Vec<_>>()
                                                        })
                                                    },
                                                    |(thread, message)| (*thread, message.id),
                                                    move |row, _| {
                                                        message_view(row.get_untracked().1)
                                                    },
                                                ))
                                                .child(when(
                                                    move || {
                                                        chat.active.get().pending.get().is_some()
                                                    },
                                                    || {
                                                        text("Preparing a reply…")
                                                            .test_id("chat-pending")
                                                            .text_sm()
                                                            .text_color(accent())
                                                    },
                                                )),
                                        ),
                                )
                                .child(when(
                                    move || away_from_latest.get() && !empty.get(),
                                    move || {
                                        view()
                                            .absolute()
                                            .bottom_3()
                                            .left_0()
                                            .right_0()
                                            .items_center()
                                            .pointer_events(PointerEvents::BoxNone)
                                            .child(
                                                icon_action(
                                                    "Jump to latest",
                                                    "M8 2.5v11m4.5-4.6L8 13.5 3.5 8.9",
                                                )
                                                .on_press(move || scroll_to_latest(true))
                                                .size(px(42.0))
                                                .border(px(1.0))
                                                .border_color(|| theme().border)
                                                .bg(canvas_color())
                                                .shadow_sm(),
                                            )
                                    },
                                )),
                        )
                        .child(when(empty, move || welcome(chat)))
                        .child(view().flex_grow(move || {
                            if empty.get() && !desktop() {
                                1.0_f32
                            } else {
                                0.0
                            }
                        }))
                        .child(composer(chat))
                        .child(
                            view()
                                .flex_grow(move || {
                                    if empty.get() && desktop() {
                                        1.5_f32
                                    } else {
                                        0.0
                                    }
                                })
                                .test_id("chat-composer-spacer"),
                        ),
                ),
        )
        .child(when(
            move || !desktop() && !revealing_history.get(),
            move || {
                history_pan(
                    view()
                        .absolute()
                        .left_0()
                        .top(px(56.0))
                        .bottom(px(104.0))
                        .w(px(22.0))
                        .test_id("chat-history-edge"),
                    chat,
                    dragging_history,
                    &chat_offset,
                    false,
                )
            },
        ))
        .child(when(revealing_history, move || {
            history_pan(
                view()
                    .absolute()
                    .left(static_offset)
                    .top_0()
                    .bottom_0()
                    .w(|| px(window().width.0 - history_width()))
                    .bind_translate_x(&translation)
                    .bg(ink().opacity(0.08))
                    .rounded_l(px(22.0))
                    .role(AccessibilityRole::Button)
                    .label("Return to chat")
                    .test_id("chat-history-return")
                    .on_press(move || {
                        chat.close_history();
                    }),
                chat,
                dragging_history,
                &chat_offset,
                true,
            )
        }))
}

fn header(
    chat: Chat,
    go_components: impl Fn() + 'static,
    toggle_theme: impl Fn() + 'static,
) -> View {
    let menu = signal(false);
    view()
        .flex_row()
        .justify_between()
        .items_center()
        .flex_shrink_0()
        .gap_2()
        .px_3()
        .min_h(px(56.0))
        .border_b(px(1.0))
        .border_color(|| theme().border)
        .child(
            view()
                .flex_row()
                .items_center()
                .gap_2()
                .min_w(px(0.0))
                .child(when(
                    || !desktop(),
                    move || {
                        icon_action("History", MENU_ICON)
                            .on_press(move || chat.history_open.set(true))
                            .size(px(44.0))
                            .element_ref(&chat.history_trigger)
                            .accessibility_state(move || AccessibilityState {
                                expanded: Some(chat.history_open.get()),
                                ..Default::default()
                            })
                    },
                ))
                .child(
                    view()
                        .min_w(px(0.0))
                        .child(
                            text(move || SharedString::from(chat.active.get().title.get()))
                                .text_sm()
                                .font_weight(FontWeight::SEMIBOLD)
                                .truncate(),
                        )
                        .child(
                            text("Relay workspace")
                                .text_xs()
                                .text_color(|| theme().muted_foreground)
                                .truncate(),
                        ),
                ),
        )
        .child(
            view()
                .flex_row()
                .items_center()
                .gap_1()
                .child(
                    icon_action("Start new chat", EDIT_ICON)
                        .on_press(move || chat.new_thread())
                        .size(px(44.0))
                        .test_id("chat-new"),
                )
                .child(
                    Popover::new(
                        PopoverTrigger::render(
                            icon_action("Chat options", MORE_ICON)
                                .surface()
                                .size(px(44.0)),
                        ),
                        PopoverContent::new()
                            .label("Chat options")
                            .align(Align::End)
                            .width(196.0)
                            .child(
                                action("Theme")
                                    .on_press(move || {
                                        menu.set(false);
                                        toggle_theme();
                                    })
                                    .justify_start()
                                    .h(px(44.0)),
                            )
                            .child(
                                action("Components")
                                    .on_press(go_components)
                                    .justify_start()
                                    .h(px(44.0)),
                            ),
                    )
                    .open(menu),
                ),
        )
}

fn action(label: impl IntoReactive<SharedString>) -> Button {
    Button::new(label)
        .variant(ButtonVariant::Ghost)
        .radius(8.0)
        .pointer_cursor()
}

fn icon_action(label: &'static str, path: &'static str) -> Button {
    action(label)
        .size(ButtonSize::Icon)
        .icon_start(icon(path, false))
        .radius(22.0)
}

fn history(chat: Chat, mobile_search: Option<(Signal<bool>, ElementRef)>) -> View {
    let query = signal(String::new());
    let visible_threads = computed(move || {
        let query = query.with(|value| value.trim().to_lowercase());
        let query = if mobile_search.is_some_and(|(shown, _)| !shown.get()) {
            String::new()
        } else {
            query
        };
        chat.threads.with(|threads| {
            threads
                .iter()
                .filter(|thread| {
                    query.is_empty()
                        || thread
                            .title
                            .with(|title| title.to_lowercase().contains(&query))
                })
                .copied()
                .collect::<Vec<_>>()
        })
    });
    let list = view()
        .gap_1()
        .role(AccessibilityRole::Navigation)
        .label("Chat history")
        .child(when(
            move || visible_threads.with(Vec::is_empty),
            || {
                text("No matching chats")
                    .text_sm()
                    .px_2()
                    .text_color(|| theme().muted_foreground)
            },
        ))
        .child(each(
            visible_threads,
            |thread| thread.id,
            move |thread, _| {
                let thread = thread.get_untracked();
                action(move || SharedString::from(thread.title.get()))
                    .on_press(move || chat.select(thread))
                    .justify_start()
                    .h(px(46.0))
                    .style_when(
                        move || chat.active.get().id == thread.id,
                        |s| s.bg(tint()).text_color(ink()),
                    )
            },
        ));
    let search = move || {
        input()
            .label("Search chats")
            .placeholder("Search chats")
            .h(px(44.0))
            .value(move || query.get())
            .on_change(move |value: &str| query.set(value.to_owned()))
            .when_some(
                mobile_search.map(|(_, reference)| reference),
                |input, reference| input.element_ref(&reference),
            )
    };
    let new_chat = move || {
        Button::new("New chat")
            .variant(ButtonVariant::Default)
            .icon_start(icon(EDIT_ICON, false))
            .radius(20.0)
            .on_press(move || chat.new_thread())
            .self_start()
            .h(px(44.0))
            .bg(accent())
            .text_color(canvas_color())
    };
    view()
        .gap_3()
        .px_3()
        .pb_4()
        .flex_1()
        .min_h(px(0.0))
        .child((mobile_search.is_none()).then(new_chat))
        .child(when(
            move || mobile_search.is_none_or(|(shown, _)| shown.get()),
            search,
        ))
        .child(
            text("Recent chats")
                .text_sm()
                .font_weight(FontWeight::MEDIUM)
                .text_color(|| theme().muted_foreground)
                .px_3()
                .pt_2(),
        )
        .child(scroll().min_h(px(0.0)).flex_1().child(list))
        .child((mobile_search.is_some()).then(new_chat))
}

fn welcome(chat: Chat) -> View {
    view()
        .w_full()
        .max_w(px(760.0))
        .self_center()
        .px_4()
        .pb_4()
        .items_center()
        .gap_3()
        .child(
            text("Start a conversation")
                .role(AccessibilityRole::Header)
                .text_size(move || px(if desktop() { 32.0 } else { 25.0 }))
                .font_weight(FontWeight::BOLD)
                .text_center(),
        )
        .child(when(
            || window().height.0 >= 500.0,
            move || {
                view()
                    .flex_row()
                    .flex_wrap()
                    .justify_center()
                    .gap_2()
                    .children(
                        [
                            "Sketch a project plan",
                            "Explain a concept",
                            "Draft an outline",
                        ]
                        .into_iter()
                        .map(move |prompt| {
                            action(prompt)
                                .variant(ButtonVariant::Outline)
                                .radius(18.0)
                                .on_press(move || {
                                    chat.active.get_untracked().draft.set(prompt.into());
                                    chat.editor.focus();
                                })
                                .h(px(44.0))
                        }),
                    )
            },
        ))
}

fn file_size(bytes: u64) -> String {
    if bytes < 1024 {
        format!("{bytes} B")
    } else if bytes < 1024 * 1024 {
        format!("{:.1} KB", bytes as f64 / 1024.0)
    } else {
        format!("{:.1} MB", bytes as f64 / (1024.0 * 1024.0))
    }
}

fn file_label(file: &Attachment) -> View {
    view()
        .gap_1()
        .min_w(px(0.0))
        .flex_1()
        .child(text(file.name.clone()).text_sm().truncate())
        .child(
            text(file_size(file.bytes))
                .text_xs()
                .text_color(|| theme().muted_foreground),
        )
}

fn message_view(message: Message) -> View {
    if message.local_reply {
        let copied = signal(false);
        let body = stored(message.text);
        return view()
            .test_id("chat-reply")
            .gap_1()
            .items_start()
            .child(
                text("Relay")
                    .text_xs()
                    .font_weight(FontWeight::BOLD)
                    .text_color(accent()),
            )
            .child(view().w_full().gap_3().children(body.with(|body| {
                body.split("\n\n")
                    .map(|paragraph| {
                        text(paragraph.to_owned())
                            .text_base()
                            .line_height(px(25.0))
                            .selectable(true)
                    })
                    .collect::<Vec<_>>()
            })))
            .child(
                action(move || {
                    SharedString::from(if copied.get() { "Copied" } else { "Copy reply" })
                })
                .size(ButtonSize::Icon)
                .icon_start(dynamic(move || {
                    icon(if copied.get() { CHECK_ICON } else { COPY_ICON }, false)
                }))
                .on_press(move || {
                    let _ = set_clipboard_text(body.with(|text| text.clone()));
                    copied.set(true);
                })
                .size(px(42.0))
                .text_color(|| theme().muted_foreground),
            );
    }
    view()
        .test_id("chat-message")
        .self_end()
        .max_w(percentage(0.86))
        .min_w(px(0.0))
        .gap_2()
        .px_4()
        .py_3()
        .rounded(px(19.0))
        .bg(tint())
        .child((!message.text.is_empty()).then(|| {
            text(message.text)
                .text_base()
                .line_height(px(23.0))
                .selectable(true)
        }))
        .children(
            message
                .attachments
                .iter()
                .map(|file| file_label(file).flex_grow(0.0)),
        )
}

fn attachment_menu(chat: Chat) -> impl IntoElement {
    let open = signal(false);
    let first = element_ref();
    let below_trigger = signal(false);
    let toward_trigger = move || px(if below_trigger.get() { -8.0 } else { 8.0 });
    let attach = move |photos, label, path, reference| {
        action(label)
            .icon_start(
                view()
                    .size(px(34.0))
                    .items_center()
                    .justify_center()
                    .rounded_full()
                    .bg(tint())
                    .child(icon(path, false)),
            )
            .on_press(move || {
                open.set(false);
                chat.pick(photos);
            })
            .justify_start()
            .gap_3()
            .h(px(54.0))
            .when_some(reference, |button, reference| {
                button.element_ref(&reference)
            })
    };
    popover()
        .open(move || Some(open.get()))
        .on_open_change(move |event: &PopoverEvent| {
            if let PopoverEvent::OpenChange(next, _) = event {
                open.set(*next);
            }
        })
        .on_open(move || first.focus())
        .on_position(move |event: &PopoverEvent| {
            if let PopoverEvent::Position(side, _, _) = event {
                below_trigger.set(*side == Placement::Bottom);
            }
        })
        .placement(Placement::Top)
        .align(Align::Start)
        .margin(px(12.0))
        .offset(px(9.0))
        .popup_class(move || {
            Some(SharedString::from(if below_trigger.get() {
                "origin-top-left"
            } else {
                "origin-bottom-left"
            }))
        })
        .popup_starting_style(move |style| {
            style.opacity(0.0).scale(0.90).translate_y(toward_trigger)
        })
        .popup_ending_style(move |style| {
            style
                .opacity(0.0)
                .scale(0.90)
                .translate_y(toward_trigger)
                .duration(160.0)
                .ease_in()
        })
        .popup_style(|style| {
            style
                .w(|| px((window().width.0 - 28.0).clamp(0.0, 268.0)))
                .rounded(px(25.0))
                .bg(canvas_color())
                .shadow_xl()
                .border(px(1.0))
                .border_color(|| theme().border)
                .transition()
                .duration(240.0)
                .ease_bezier(0.2, 0.75, 0.25, 1.0)
        })
        .trigger(
            icon_action("Add attachment", PLUS_ICON)
                .disabled(move || {
                    chat.picker_open.get()
                        || chat.active.get().attachments.with(Vec::len) >= FILE_LIMIT
                })
                .surface()
                .size(px(44.0)),
        )
        .child(
            view()
                .role(AccessibilityRole::Dialog)
                .label("Add attachment")
                .p_2()
                .gap_1()
                .child(attach(true, "Photos", PHOTO_ICON, Some(first)))
                .child(attach(false, "Files", FILE_ICON, None)),
        )
}

fn composer(chat: Chat) -> View {
    let pending = computed(move || {
        let thread = chat.active.get();
        thread
            .attachments
            .get()
            .into_iter()
            .map(|file| (thread, file))
            .collect::<Vec<_>>()
    });
    view()
        .flex_shrink_0()
        .w_full()
        .max_w(px(760.0))
        .self_center()
        .px_4()
        .pt_2()
        .test_id("chat-composer")
        .pb(|| safe_area().bottom + px(10.0))
        .gap_2()
        .child(
            view()
                .bg(tint().opacity(0.72))
                .rounded(px(27.0))
                .p_1()
                .child(when(
                    move || !pending.with(Vec::is_empty),
                    move || {
                        scroll().max_h(px(100.0)).child(view().gap_1().child(each(
                            pending,
                            |(thread, file)| (thread.id, file.id),
                            move |row, _| {
                                let (thread, file) = row.get_untracked();
                                view()
                                    .flex_row()
                                    .items_center()
                                    .gap_2()
                                    .min_w(px(0.0))
                                    .px_2()
                                    .rounded(px(8.0))
                                    .bg(canvas_color())
                                    .child(file_label(&file))
                                    .child(
                                        action(format!("Remove {}", file.name))
                                            .size(ButtonSize::Icon)
                                            .icon_start(icon(CLOSE_ICON, false))
                                            .on_press(move || {
                                                thread.attachments.update(|files| {
                                                    files.retain(|f| f.id != file.id)
                                                })
                                            })
                                            .size(px(44.0)),
                                    )
                            },
                        )))
                    },
                ))
                .child(
                    view()
                        .flex_row()
                        .items_end()
                        .gap_1()
                        .child(attachment_menu(chat))
                        .child(
                            native_input()
                                .multiline(true)
                                .label("Message")
                                .text_base()
                                .line_height(px(24.0))
                                .text_color(ink())
                                .px_1()
                                .py_2()
                                .border(px(0.0))
                                .outline(px(0.0))
                                .focus_visible(|style| style.underline().underline_offset(px(3.0)))
                                .placeholder(move || {
                                    if chat.active.get().messages.with(Vec::is_empty) {
                                        "Ask Relay"
                                    } else {
                                        "Follow up"
                                    }
                                })
                                .element_ref(&chat.editor)
                                .bg(AdaptiveColor::TRANSPARENT)
                                .min_w(px(0.0))
                                .w(auto())
                                .flex_1()
                                .min_h(px(44.0))
                                .max_h(px(120.0))
                                .submit_behavior(SubmitBehavior::Submit)
                                .value(move || chat.active.get().draft.get())
                                .on_change(move |value: &str| {
                                    chat.active.get_untracked().draft.set(value.to_owned())
                                })
                                .on_submit(move |_: &str| chat.send()),
                        )
                        .child(
                            action(move || {
                                if chat.active.get().pending.get().is_some() {
                                    "Stop reply"
                                } else {
                                    "Send"
                                }
                            })
                            .size(ButtonSize::Icon)
                            .radius(22.0)
                            .icon_start(dynamic(move || {
                                let stopping = chat.active.get().pending.get().is_some();
                                icon(if stopping { STOP_ICON } else { SEND_ICON }, stopping)
                            }))
                            .disabled(move || {
                                let thread = chat.active.get();
                                thread.pending.get().is_none() && !thread.can_send()
                            })
                            .on_press(move || {
                                let thread = chat.active.get_untracked();
                                if thread.pending.get_untracked().is_some() {
                                    thread.pending.set(None);
                                } else {
                                    chat.send();
                                }
                            })
                            .size(px(44.0))
                            .bg(accent())
                            .text_color(canvas_color()),
                        ),
                ),
        )
        .child(
            text("Local demo · No files are uploaded.")
                .text_center()
                .text_xs()
                .text_color(|| theme().muted_foreground),
        )
}
