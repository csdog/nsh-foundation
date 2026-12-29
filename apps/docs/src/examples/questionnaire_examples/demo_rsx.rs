use components::{questionnaire::*, rsx};
use nsh_core::prelude::*;

pub fn example() -> impl IntoElement {
    const ITEMS: &[QuestionnaireItem] = &[
        QuestionnaireItem::new("direction", "What should the agent build next?").choices(&[
            QuestionnaireChoice::new("tool-calls", "Tool call timeline"),
            QuestionnaireChoice::new("approvals", "Approval checkpoints"),
            QuestionnaireChoice::new("handoffs", "Sub-agent handoffs"),
        ]),
        QuestionnaireItem::new("signals", "What should every progress update include?")
            .multiple()
            .optional()
            .choices(&[
                QuestionnaireChoice::new("progress", "Progress"),
                QuestionnaireChoice::new("decisions", "Decisions"),
                QuestionnaireChoice::new("risks", "Risks"),
                QuestionnaireChoice::new("next-step", "Next step"),
            ]),
        QuestionnaireItem::new("timing", "When should work begin?").choices(&[
            QuestionnaireChoice::new("now", "Start now"),
            QuestionnaireChoice::new("next-cycle", "Next development cycle"),
            QuestionnaireChoice::new("backlog", "Add it to the backlog"),
        ]),
    ];
    rsx! {
        <Div>
            {Questionnaire::new(ITEMS).shortcuts(QuestionnaireShortcuts::Letters).submit_label("Save plan")}
        </Div>
    }
}
