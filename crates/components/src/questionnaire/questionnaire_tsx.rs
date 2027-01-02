//! Native Shell TSX bindings.
use nsh_core::prelude::*;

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

pub fn register(registry: &mut Registry) {
    registry.register::<Questionnaire>();
}
