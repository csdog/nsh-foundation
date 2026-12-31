//! Native Shell bindings for Foundation display components.
use crate::{alert, card, code_block as code, separator};
use nsh_core::{element::Slot, prelude::*};

/// Add these components to an application's native module.
pub fn register(registry: &mut Registry) {
    registry
        .register::<Calendar>()
        .register::<Questionnaire>()
        .register::<MessageScroller>()
        .register::<Sidebar>()
        .register::<Attachment>()
        .register::<Trace>()
        .register::<TraceLine>()
        .register::<NativeSelect>()
        .register::<Slider>()
        .register::<InputOtp>()
        .register::<Spinner>()
        .register::<Kbd>()
        .register::<AspectRatio>()
        .register::<Separator>()
        .register::<Card>()
        .register::<Item>()
        .register::<Alert>()
        .register::<CodeBlock>();
}

#[derive(Debug, Clone, PartialEq, Props)]
pub struct SpinnerProps {
    pub size: Prop<Option<f32>>,
}

/// Indeterminate loading indicator.
#[component]
pub fn Spinner(props: SpinnerProps, _cx: Scope<NoEvent>) -> impl IntoElement {
    crate::spinner::Spinner::new().size(props.size.get().unwrap_or(16.))
}

#[derive(Debug, Clone, PartialEq, Props)]
pub struct KbdProps {
    pub text: Prop<SharedString>,
}

/// A keyboard shortcut.
#[component]
pub fn Kbd(props: KbdProps, _cx: Scope<NoEvent>) -> impl IntoElement {
    crate::kbd::Kbd::new(props.text)
}

#[derive(Debug, Clone, PartialEq, Props)]
pub struct AspectRatioProps {
    pub ratio: Prop<f32>,
    pub children: Prop<Children>,
}

/// A frame sized from the available width.
#[component]
pub fn AspectRatio(props: AspectRatioProps, _cx: Scope<NoEvent>) -> impl IntoElement {
    crate::aspect_ratio::AspectRatio::new(props.ratio, props.children)
}

#[derive(Debug, Clone, PartialEq, Props)]
pub struct SeparatorProps {
    #[prop(default)]
    pub vertical: Prop<bool>,
}

/// A horizontal or vertical divider.
#[component]
pub fn Separator(props: SeparatorProps, _cx: Scope<NoEvent>) -> impl IntoElement {
    let mut separator = separator::Separator::new();
    if props.vertical.get() {
        separator = separator.orientation(separator::SeparatorOrientation::Vertical);
    }
    separator
}

#[derive(Debug, Clone, PartialEq, Props)]
pub struct CardProps {
    pub title: Prop<SharedString>,
    pub description: Prop<Option<SharedString>>,
    pub media: Prop<Option<Slot>>,
    pub spacing: Prop<Option<f32>>,
    #[prop(default)]
    pub small: Prop<bool>,
    #[prop(default)]
    pub edge_to_edge: Prop<bool>,
    pub children: Prop<Children>,
}

/// A titled card with optional media and arbitrary body content.
#[component]
pub fn Card(props: CardProps, _cx: Scope<NoEvent>) -> impl IntoElement {
    let mut header = card::CardHeader::new().title(card::CardTitle::new(props.title));
    if let Some(description) = props.description.get() {
        header = header.description(card::CardDescription::new(description));
    }
    let mut content = card::CardContent::new(props.children);
    if props.edge_to_edge.get() {
        content = content.edge_to_edge();
    }
    let mut card = card::Card::new().header(header).content(content);
    if props.media.get().is_some() {
        card = card.media(props.media.place(|slot| slot));
    }
    if let Some(spacing) = props.spacing.get() {
        card = card.spacing(spacing);
    }
    if props.small.get() {
        card = card.size(card::CardSize::Small);
    }
    card
}

#[derive(Debug, Clone, PartialEq, Props)]
pub struct ItemProps {
    pub title: Prop<SharedString>,
    pub description: Prop<Option<SharedString>>,
    #[prop(default)]
    pub variant: Prop<crate::item::ItemVariant>,
    #[prop(default)]
    pub size: Prop<crate::item::ItemSize>,
    pub media: Prop<Option<Slot>>,
    #[prop(default)]
    pub media_variant: Prop<crate::item::ItemMediaVariant>,
    pub actions: Prop<Option<Slot>>,
    pub header: Prop<Option<Slot>>,
    pub rtl: Prop<Option<bool>>,
}

/// A list row with a title, optional description, and leading and trailing slots.
#[component]
pub fn Item(props: ItemProps, _cx: Scope<NoEvent>) -> impl IntoElement {
    use crate::direction::{Direction, DirectionProvider, use_direction};
    use crate::item::{
        Item, ItemActions, ItemContent, ItemDescription, ItemHeader, ItemMedia, ItemTitle,
    };

    let ambient = use_direction();
    let direction = move || match props.rtl.get() {
        Some(true) => Direction::Rtl,
        Some(false) => Direction::Ltr,
        None => ambient.get(),
    };
    DirectionProvider::new(direction, move || {
        let mut content = ItemContent::new().title(ItemTitle::new(props.title));
        if let Some(description) = props.description.get() {
            content = content.description(ItemDescription::new(description));
        }
        let mut row = Item::new()
            .variant(props.variant.get())
            .size(props.size.get())
            .content(content);
        if props.header.get().is_some() {
            row = row.header(ItemHeader::new().child(props.header.place(|slot| slot)));
        }
        if props.media.get().is_some() {
            row = row.media(
                ItemMedia::new(props.media.place(|slot| slot)).variant(props.media_variant.get()),
            );
        }
        if props.actions.get().is_some() {
            row = row.actions(ItemActions::new().child(props.actions.place(|slot| slot)));
        }
        row
    })
}

#[derive(Debug, Clone, PartialEq, Props)]
pub struct AlertProps {
    pub title: Prop<SharedString>,
    #[prop(default)]
    pub destructive: Prop<bool>,
    pub action: Prop<Option<Slot>>,
    pub children: Prop<Children>,
}

/// A status message with an optional action.
#[component]
pub fn Alert(props: AlertProps, _cx: Scope<NoEvent>) -> impl IntoElement {
    let mut alert = alert::Alert::new()
        .title(alert::AlertTitle::new(props.title))
        .description(alert::AlertDescription::render(props.children));
    if props.destructive.get() {
        alert = alert.variant(alert::AlertVariant::Destructive);
    }
    if props.action.get().is_some() {
        alert = alert.action(alert::AlertAction::new(props.action.place(|slot| slot)));
    }
    alert
}

#[derive(Debug, Clone, PartialEq, Props)]
pub struct CodeBlockProps {
    pub source: Prop<SharedString>,
    pub title: Prop<Option<SharedString>>,
    pub language: Prop<Option<SharedString>>,
    pub start_line: Prop<Option<u32>>,
    #[prop(default)]
    pub highlighted: Prop<Vec<u32>>,
    pub max_height: Prop<Option<f32>>,
    pub limit: Prop<Option<u32>>,
    #[prop(default)]
    pub wrap: Prop<bool>,
    #[prop(default)]
    pub diff: Prop<bool>,
    #[prop(default)]
    pub copy: Prop<bool>,
    #[prop(default)]
    pub small: Prop<bool>,
    #[prop(default)]
    pub destructive: Prop<bool>,
}

/// Selectable code with optional line numbers, header, and copy action.
#[component]
pub fn CodeBlock(props: CodeBlockProps, _cx: Scope<NoEvent>) -> impl IntoElement {
    dynamic(move || render_code_block(props.clone()))
}

fn render_code_block(props: CodeBlockProps) -> impl IntoElement {
    let mut body = code::CodeBlockContent::new(props.source)
        .wrap(props.wrap)
        .limit(move || props.limit.get().map(|n| n as usize));
    if let Some(language) = props.language.get() {
        body = body.language(language);
    }
    body = body.highlighted(
        &props
            .highlighted
            .get()
            .iter()
            .map(|line| *line as usize)
            .collect::<Vec<_>>(),
    );
    if let Some(start) = props.start_line.get() {
        body = body.line_numbers(start);
    }
    if let Some(height) = props.max_height.get() {
        body = body.max_height(height);
    }
    if props.diff.get() {
        body = body.diff();
    }
    let mut block = code::CodeBlock::new(body);
    let actions =
        || code::CodeBlockActions::new().child(code::CodeBlockCopyButton::new(props.source));
    if let Some(title) = props.title.get() {
        let mut header = code::CodeBlockHeader::new(code::CodeBlockTitle::new(title));
        if props.copy.get() {
            header = header.actions(actions());
        }
        block = block.header(header);
    } else if props.copy.get() {
        block = block.actions(actions());
    }
    if props.small.get() {
        block = block.size(code::CodeBlockSize::Small);
    }
    if props.destructive.get() {
        block = block.variant(code::CodeBlockVariant::Destructive);
    }
    block
}

#[derive(Debug, Clone, PartialEq, Props)]
pub struct InputOtpProps {
    pub accessibility_label: Prop<SharedString>,
    pub length: Prop<u32>,
    pub value: Prop<SharedString>,
    pub group_size: Prop<Option<u32>>,
    #[prop(default)]
    pub alphanumeric: Prop<bool>,
    #[prop(default)]
    pub disabled: Prop<bool>,
    #[prop(default)]
    pub invalid: Prop<bool>,
}

#[derive(Debug, Clone, PartialEq, Event)]
pub enum InputOtpEvent {
    #[args(value)]
    Change(SharedString),
}

/// One editable code with an optional separator between groups.
#[component]
pub fn InputOtp(props: InputOtpProps, cx: Scope<InputOtpEvent>) -> impl IntoElement {
    use crate::input_otp::{InputOtp, InputOtpGroup, InputOtpPattern, InputOtpSeparator};
    let length = props.length.get().clamp(1, 64) as usize;
    let value = signal(props.value.get().to_string());
    effect(move || {
        let next = props.value.get();
        if !value.with_untracked(|s| s == next.as_str()) {
            value.set(next.to_string());
        }
    });
    let mut otp = InputOtp::new(props.accessibility_label, length)
        .value(value)
        .disabled(props.disabled)
        .invalid(props.invalid)
        .on_change(move |code| cx.emit(InputOtpEvent::Change(code.to_owned().into())));
    if props.alphanumeric.get() {
        otp = otp.pattern(InputOtpPattern::Alphanumeric);
    }
    if let Some(size) = props.group_size.get().filter(|n| *n > 0) {
        let size = size as usize;
        for start in (0..length).step_by(size) {
            if start > 0 {
                otp = otp.separator(InputOtpSeparator::new());
            }
            otp = otp.group(InputOtpGroup::slots(start..(start + size).min(length)));
        }
    }
    otp
}

#[derive(Debug, Clone, PartialEq, Props)]
pub struct NativeSelectProps {
    pub accessibility_label: Prop<SharedString>,
    pub items: Prop<Vec<nsh_base::SelectItem>>,
    pub placeholder: Prop<SharedString>,
    #[prop(default)]
    pub disabled: Prop<bool>,
    #[prop(default)]
    pub invalid: Prop<bool>,
}

#[derive(Debug, Clone, PartialEq, Event)]
pub enum NativeSelectEvent {
    #[args(value)]
    Change(Option<SharedString>),
}

/// Present labeled options, preserving adjacent option groups.
#[component]
pub fn NativeSelect(props: NativeSelectProps, cx: Scope<NativeSelectEvent>) -> impl IntoElement {
    use crate::native_select::{NativeSelect, NativeSelectOptGroup, NativeSelectOption};
    let mut control = NativeSelect::new(props.accessibility_label.get())
        .placeholder(props.placeholder.get())
        .disabled(props.disabled)
        .invalid(props.invalid)
        .on_change(move |value| cx.emit(NativeSelectEvent::Change(value)));
    let items = props.items.get();
    let option = |item: &nsh_base::SelectItem| {
        NativeSelectOption::new(item.value.clone(), item.title.clone()).disabled(item.disabled)
    };
    for group in items.chunk_by(|a, b| a.group == b.group) {
        if let Some(label) = &group[0].group {
            let choices = group
                .iter()
                .fold(NativeSelectOptGroup::new(label.clone()), |choices, item| {
                    choices.option(option(item))
                });
            control = control.group(choices);
        } else {
            for item in group {
                control = control.option(option(item));
            }
        }
    }
    control
}

#[derive(Debug, Clone, PartialEq, Props)]
pub struct CalendarProps {
    pub default_value: Prop<Option<SharedString>>,
    pub cell_size: Prop<Option<f32>>,
    #[prop(default)]
    pub week_numbers: Prop<bool>,
    #[prop(default)]
    pub persian: Prop<bool>,
    #[prop(default)]
    pub rtl: Prop<bool>,
}

#[derive(Debug, Clone, PartialEq, Event)]
pub enum CalendarEvent {
    #[args(value)]
    Change(SharedString),
}

/// Local civil date picker with Foundation's alternate calendar and week numbers.
#[component]
pub fn Calendar(props: CalendarProps, cx: Scope<CalendarEvent>) -> impl IntoElement {
    use crate::calendar::{Calendar, local_today};
    let date = props
        .default_value
        .get()
        .and_then(|s| s.parse::<chrono::NaiveDate>().ok())
        .unwrap_or_else(local_today);
    let mut calendar = Calendar::new()
        .default_value(date)
        .persian(props.persian.get())
        .week_numbers(props.week_numbers.get())
        .rtl(props.rtl.get())
        .on_change(move |date| {
            cx.emit(CalendarEvent::Change(
                date.format("%Y-%m-%d").unwrap_or_default().into(),
            ))
        });
    if let Some(size) = props.cell_size.get() {
        calendar = calendar.cell_size(size);
    }
    calendar
}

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

use crate::questionnaire::{AnswerMatch, Question};

#[derive(Debug, Clone, Default, PartialEq, JsObject)]
pub struct QuestionnaireRule {
    pub matches: Vec<AnswerMatch>,
    pub item: String,
    pub message: String,
}

#[derive(Debug, Clone, Default, PartialEq, JsObject)]
pub struct SubmittedAnswer {
    pub name: String,
    pub values: Vec<String>,
}

#[derive(Debug, Clone, PartialEq, Props)]
pub struct QuestionnaireProps {
    /// Initial question definitions in navigation order.
    pub items: Prop<Vec<Question>>,
    pub submit_label: Prop<String>,
    #[prop(default)]
    pub letter_shortcuts: Prop<bool>,
    pub validation: Prop<Option<QuestionnaireRule>>,
    pub initial_item: Prop<Option<String>>,
    pub active_index: Prop<Option<u32>>,
    #[prop(default)]
    pub animated: Prop<bool>,
    #[prop(default)]
    pub require_answer: Prop<bool>,
    #[prop(default)]
    pub reset: Prop<bool>,
    #[prop(default)]
    pub hide_skip: Prop<bool>,
    #[prop(default)]
    pub number_shortcuts: Prop<bool>,
}

#[derive(Debug, Clone, PartialEq, Event)]
pub enum QuestionnaireEvent {
    #[args(index)]
    Navigate(u32),
    #[args(answers)]
    Submit(Vec<SubmittedAnswer>),
}

/// Render the Foundation questionnaire and report the submitted answers.
#[component]
pub fn Questionnaire(props: QuestionnaireProps, cx: Scope<QuestionnaireEvent>) -> impl IntoElement {
    use crate::questionnaire::{Questionnaire, QuestionnaireShortcuts};
    let mut form = Questionnaire::from_questions(props.items.get(), props.submit_label.get());
    if let Some(name) = props.initial_item.get() {
        form = form.default_item(&name);
    }
    if let Some(index) = props.active_index.get() {
        let active = signal(index as usize);
        effect(move || {
            if let Some(index) = props.active_index.get() {
                if active.get_untracked() != index as usize {
                    active.set(index as usize);
                }
            }
        });
        effect(move || cx.emit(QuestionnaireEvent::Navigate(active.get() as u32)));
        form = form.active_item(active);
    }
    if let Some(rule) = props.validation.get() {
        form = form.validate(move |answers| {
            if !rule.matches.is_empty()
                && rule
                    .matches
                    .iter()
                    .all(|m| answers.all(&m.name).contains(&m.value))
            {
                return Err(crate::questionnaire::QuestionnaireError::new(
                    rule.item.clone(),
                    rule.message.clone(),
                ));
            }
            Ok(())
        });
    }
    form.animated(props.animated.get())
        .reset_action(props.reset.get())
        .skip_action(!props.hide_skip.get())
        .disable_unanswered(props.require_answer.get())
        .shortcuts(move || {
            if props.letter_shortcuts.get() {
                QuestionnaireShortcuts::Letters
            } else if props.number_shortcuts.get() {
                QuestionnaireShortcuts::Numbers
            } else {
                QuestionnaireShortcuts::None
            }
        })
        .on_submit(move |result| {
            cx.emit(QuestionnaireEvent::Submit(
                result
                    .iter()
                    .map(|(name, values)| SubmittedAnswer {
                        name: name.to_owned(),
                        values: values.to_vec(),
                    })
                    .collect(),
            ));
        })
}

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

#[derive(Debug, Clone, PartialEq, Props)]
pub struct SidebarProps {
    pub items: Prop<Vec<SharedString>>,
    pub open: Prop<Option<bool>>,
    #[prop(default)]
    pub rtl: Prop<bool>,
    /// Enable Mod+B only for a single app-level sidebar.
    #[prop(default)]
    pub shortcut: Prop<bool>,
    pub children: Prop<Children>,
}

#[derive(Debug, Clone, PartialEq, Event)]
pub enum SidebarEvent {
    #[args(index)]
    Select(u32),
    #[args(open)]
    OpenChange(bool),
}

/// Responsive Foundation sidebar with an icon rail and a mobile sheet.
#[component]
pub fn Sidebar(props: SidebarProps, cx: Scope<SidebarEvent>) -> impl IntoElement {
    use crate::sidebar::{
        Sidebar, SidebarCollapsible, SidebarProvider, SidebarSide, SidebarState, SidebarTrigger,
        sidebar_content, sidebar_inset,
    };
    use nsh_core::element::LayoutDirection;
    let initial = props.open.get();
    SidebarProvider::new(move |state: SidebarState| {
        // Register the opener before even an initially open mobile sheet,
        // so controlled and trigger-driven closes restore the same focus.
        let trigger = SidebarTrigger::new(state);
        if state.is_mobile() && initial == Some(true) {
            state.toggle();
        }
        let previous = stored(None::<(bool, bool)>);
        effect(move || {
            let mobile = state.is_mobile();
            let active = if mobile {
                state.open_mobile
            } else {
                state.open
            };
            let actual = active.get();
            let requested = props.open.get();
            // Only internal actions request a parent update. Initial state,
            // breakpoint changes and prop writes must not echo back to JS.
            let desired = requested.unwrap_or(actual);
            let last = previous.replace(Some((mobile, desired)));
            if last.is_some_and(|(was_mobile, was_open)| was_mobile == mobile && was_open != actual)
            {
                cx.emit(SidebarEvent::OpenChange(actual));
            }
            if actual != desired {
                state.toggle();
            }
        });
        let main = sidebar_inset().child(trigger).child(props.children);
        let rtl = props.rtl.get();
        let sidebar = Sidebar::new(state, move |parts| {
            view().size_full().child(sidebar_content(dynamic(move || {
                view()
                    .gap_1()
                    .children(props.items.get().into_iter().enumerate().map(
                        move |(index, label)| {
                            let icon = label.chars().next().unwrap_or_default().to_string();
                            view()
                                .flex_row()
                                .items_center()
                                .gap_2()
                                .p_2()
                                .role(AccessibilityRole::Button)
                                .focusable(true)
                                .focus_visible(|style| {
                                    style.ring(px(2.)).ring_color(nsh_base::theme().ring)
                                })
                                .label(label.clone())
                                .child(text(icon).text_sm())
                                .child(parts.expanded_only(text(label).text_sm()))
                                .on_press(move || {
                                    if state.is_mobile() && state.open_mobile.get_untracked() {
                                        state.toggle();
                                    }
                                    cx.emit(SidebarEvent::Select(index as u32));
                                })
                        },
                    ))
            })))
        })
        .widths(200., 260., 48.)
        .rail(true)
        .collapsible(SidebarCollapsible::Icon)
        .side(if rtl {
            SidebarSide::Right
        } else {
            SidebarSide::Left
        })
        .direction(if rtl {
            LayoutDirection::Rtl
        } else {
            LayoutDirection::Ltr
        });
        view()
            .w_full()
            .h(px(420.))
            .overflow_hidden()
            .child(sidebar.layout(main))
    })
    .default_open(initial.unwrap_or(true))
    .shortcut(props.shortcut.get())
}

#[derive(Debug, Clone, PartialEq, Props)]
pub struct TraceProps {
    pub children: Prop<Children>,
}

/// Stack trace lines and interactive steps.
#[component]
pub fn Trace(props: TraceProps, _cx: Scope<NoEvent>) -> impl IntoElement {
    crate::trace::Trace::new().child(props.children)
}

#[derive(Debug, Clone, PartialEq, Props)]
pub struct TraceLineProps {
    pub title: Prop<SharedString>,
    pub status: Prop<Option<SharedString>>,
    pub description: Prop<Option<SharedString>>,
    #[prop(default)]
    pub collapsible: Prop<bool>,
    #[prop(default)]
    pub default_open: Prop<bool>,
    pub children: Prop<Children>,
}

/// A status line with optional expandable details.
#[component]
pub fn TraceLine(props: TraceLineProps, _cx: Scope<NoEvent>) -> impl IntoElement {
    use crate::trace::{
        TraceCollapsible, TraceCollapsibleContent, TraceCollapsibleTrigger, TraceDescription,
        TraceLine, TraceStatus, TraceTitle,
    };
    let mut line = TraceLine::new(TraceTitle::new(move || props.title.get())).status(move || {
        match props.status.get().as_deref() {
            Some("running") => TraceStatus::Running,
            Some("pending") => TraceStatus::Pending,
            Some("error") => TraceStatus::Error,
            _ => TraceStatus::Default,
        }
    });
    if let Some(description) = props.description.get() {
        line = line.description(TraceDescription::new(description));
    }
    if props.collapsible.get() {
        TraceCollapsible::new(
            TraceCollapsibleTrigger::new(line),
            TraceCollapsibleContent::new(view().child(props.children)),
        )
        .default_open(props.default_open.get())
        .into_element()
    } else {
        line.into_element()
    }
}

#[derive(Debug, Clone, PartialEq, Props)]
pub struct AttachmentProps {
    pub title: Prop<SharedString>,
    pub description: Prop<SharedString>,
    pub src: Prop<Option<nsh_core::element::ImageSrc>>,
    pub state: Prop<Option<SharedString>>,
    pub size: Prop<Option<SharedString>>,
    #[prop(default)]
    pub preview: Prop<bool>,
    #[prop(default)]
    pub copy: Prop<bool>,
    #[prop(default)]
    pub removable: Prop<bool>,
}

#[derive(Debug, Clone, PartialEq, Event)]
pub enum AttachmentEvent {
    Preview,
    Copy,
    Remove,
}

/// A file card with independent preview, copy and remove actions.
#[component]
pub fn Attachment(props: AttachmentProps, cx: Scope<AttachmentEvent>) -> impl IntoElement {
    use crate::{attachment::*, ui::line_icon};
    dynamic(move || {
        let mut card = Attachment::new()
            .content(
                AttachmentContent::new(AttachmentTitle::new(props.title))
                    .description(AttachmentDescription::new(props.description)),
            )
            .size(match props.size.get().as_deref() {
                Some("sm") => AttachmentSize::Small,
                Some("xs") => AttachmentSize::ExtraSmall,
                _ => AttachmentSize::Default,
            })
            .state(move || match props.state.get().as_deref() {
                Some("uploading") => AttachmentState::Uploading,
                Some("processing") => AttachmentState::Processing,
                Some("error") => AttachmentState::Error,
                Some("idle") => AttachmentState::Idle,
                _ => AttachmentState::Done,
            });
        card = match props.src.get() {
            Some(src) => {
                card.orientation(AttachmentOrientation::Vertical)
                    .media(AttachmentMedia::image(
                        image(src)
                            .label(props.title)
                            .w_full()
                            .h_full()
                            .object_fit(ResizeMode::Cover),
                    ))
            }
            None if props.state.get().as_deref() == Some("uploading") => card.media(
                AttachmentMedia::icon(crate::spinner::Spinner::new().decorative()),
            ),
            None => {
                let path = match props.state.get().as_deref() {
                    Some("idle") => "M12 3a9 9 0 1 1 0 18 9 9 0 1 1 0-18M12 7v5l3 2",
                    Some("done") => "M5 12l5 5L20 7",
                    Some("error") => "M4 3h10l6 6v12H4zM14 3v6h6M12 10v4m0 3h.01",
                    _ if props.preview.get() => {
                        "M4 3h10l6 6v3M14 3v6h6M4 3v18h6M15 13a3 3 0 1 1 0 6 3 3 0 1 1 0-6M17 18l4 4"
                    }
                    _ if props.title.get().ends_with(".csv") => {
                        "M3 4h18v16H3zM3 10h18M3 15h18M9 10v10"
                    }
                    _ if props.title.get().ends_with(".tsx") => {
                        "M4 3h10l6 6v12H4zM14 3v6h6M10 12l-3 3 3 3M14 12l3 3-3 3"
                    }
                    _ => "M4 3h10l6 6v12H4zM14 3v6h6M8 12h8M8 16h8",
                };
                card.media(AttachmentMedia::icon(line_icon(path, 16.0)))
            }
        };
        if props.preview.get() {
            card = card.trigger(AttachmentTrigger::new(
                move || format!("Preview {}", props.title.get()),
                move || cx.emit(AttachmentEvent::Preview),
            ));
        }
        let mut actions = AttachmentActions::new();
        if props.copy.get() {
            actions = actions.child(AttachmentAction::with_icon(
                "Copy link",
                line_icon("M9 9h12v12H9zM6 15H3V3h12v3", 14.0),
                move || cx.emit(AttachmentEvent::Copy),
            ));
        }
        if props.removable.get() {
            actions = actions.child(AttachmentAction::with_icon(
                move || format!("Remove {}", props.title.get()),
                line_icon("M6 6l12 12M18 6 6 18", 12.0),
                move || cx.emit(AttachmentEvent::Remove),
            ));
        }
        if props.copy.get() || props.removable.get() {
            card = card.actions(actions);
        }
        card
    })
}
