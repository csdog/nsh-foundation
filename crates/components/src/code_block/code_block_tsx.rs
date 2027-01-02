//! Native Shell TSX bindings.
use crate::code_block as code;
use nsh_core::prelude::*;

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

pub fn register(registry: &mut Registry) {
    registry.register::<CodeBlock>();
}
