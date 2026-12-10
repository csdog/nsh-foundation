use std::{collections::BTreeMap, sync::OnceLock};

use components::{
    button::{Button, ButtonSize, ButtonVariant},
    code_block::{CodeBlock, CodeBlockContent, CodeBlockCopyButton},
    collapsible::{Collapsible, CollapsibleContent, CollapsibleTrigger},
};
use nsh_core::{AccessibilityState, Checked, prelude::*};

use super::{GEIST, block_icon, border};

struct SourceFile {
    path: String,
    content: String,
}

fn files_for(block: &str) -> Option<&'static [SourceFile]> {
    static SOURCES: OnceLock<BTreeMap<String, Vec<SourceFile>>> = OnceLock::new();
    // MIT-licensed shadcn registry files from the pinned Blocks Web reference.
    SOURCES
        .get_or_init(|| {
            let entries: BTreeMap<String, Vec<(String, String)>> =
                serde_json::from_str(include_str!("registry_sources.json"))
                    .expect("bundled shadcn registry sources");
            entries
                .into_iter()
                .map(|(block, files)| {
                    let files = files
                        .into_iter()
                        .map(|(path, content)| SourceFile { path, content })
                        .collect();
                    (block, files)
                })
                .collect()
        })
        .get(block)
        .map(Vec::as_slice)
        .filter(|files| !files.is_empty())
}

const FILE_ICON: &str = "M13 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V9z M13 2v7h7";
const FOLDER_ICON: &str =
    "M3 7V5a2 2 0 0 1 2-2h5l2 2h7a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z";

#[derive(Default)]
struct FileTree {
    folders: BTreeMap<&'static str, Self>,
    files: Vec<(&'static str, usize)>,
}

impl FileTree {
    fn new(files: &'static [SourceFile]) -> Self {
        let mut root = Self::default();
        for (index, file) in files.iter().enumerate() {
            let (directory, name) = file.path.rsplit_once('/').unwrap_or(("", &file.path));
            let mut parent = &mut root;
            for folder in directory.split('/').filter(|name| !name.is_empty()) {
                parent = parent.folders.entry(folder).or_default();
            }
            parent.files.push((name, index));
        }
        root
    }

    fn render(self, selected: Signal<usize>, depth: usize) -> View {
        let indent = px(16.0 + 22.0 * depth as f32);
        let mut children = view().gap(px(4.0));
        for (name, folder) in self.folders {
            children = children.child(
                Collapsible::new(
                    CollapsibleTrigger::render(move |open| {
                        file_row(name, indent)
                            .child(block_icon("m9 18 6-6-6-6", 16.0).style_with(move |style| {
                                style.rotate(move || if open.get() { deg(90.0) } else { deg(0.0) })
                            }))
                            .child(block_icon(FOLDER_ICON, 16.0))
                            .child(file_label(name))
                    }),
                    CollapsibleContent::new(folder.render(selected, depth + 1)),
                )
                .default_open(true)
                .reveal(false),
            );
        }
        for (name, index) in self.files {
            let active = move || selected.get() == index;
            children = children.child(
                file_row(name, indent)
                    .role(AccessibilityRole::Button)
                    .focusable(true)
                    .bg(move || {
                        if active() {
                            AdaptiveColor::rgb(0xeaeaea, 0x292929)
                        } else {
                            AdaptiveColor::TRANSPARENT
                        }
                    })
                    .accessibility_state(move || AccessibilityState {
                        pressed: Some(if active() {
                            Checked::True
                        } else {
                            Checked::False
                        }),
                        ..Default::default()
                    })
                    .on_press(move || selected.set(index))
                    .child(view().size(px(16.0)))
                    .child(block_icon(FILE_ICON, 16.0))
                    .child(file_label(name)),
            );
        }
        children
    }
}

fn file_row(name: &'static str, indent: Points) -> View {
    view()
        .label(name)
        .w_full()
        .h(px(32.0))
        .pl(indent)
        .pr(px(12.0))
        .flex_row()
        .items_center()
        .gap_2()
        .cursor_pointer()
        .hover(|style| style.bg(AdaptiveColor::rgb(0xeaeaea, 0x292929)))
        .focus_visible(|style| style.bg(AdaptiveColor::rgb(0xeaeaea, 0x292929)))
}

fn file_label(name: &'static str) -> Text {
    text(name).font_family(GEIST).text_sm().truncate()
}

fn registry_link(registry: &'static str) -> View {
    Button::new("View registry source")
        .size(ButtonSize::ExtraSmall)
        .variant(ButtonVariant::Ghost)
        .href(registry)
}

pub(super) fn panel(
    block: &'static str,
    registry: &'static str,
    selected: Signal<usize>,
    height: f32,
) -> View {
    let frame = view()
        .test_id("blocks-code-panel")
        .mr(px(14.0 - super::DESKTOP_GALLERY_GUTTER))
        .flex_row()
        .h(px(height))
        .rounded(px(12.0))
        .border(px(1.0))
        .border_color(border())
        .overflow_hidden()
        .bg(AdaptiveColor::rgb(0xfafafa, 0x171717))
        .text_color(AdaptiveColor::rgb(0x171717, 0xfafafa));

    let Some(files) = files_for(block) else {
        return frame
            .items_center()
            .justify_center()
            .child(registry_link(registry));
    };

    frame
        .child(
            view()
                .test_id("blocks-code-files")
                .w(px(288.0))
                .flex_shrink_0()
                .border_r(px(1.0))
                .border_color(border())
                .bg(AdaptiveColor::rgb(0xfafafa, 0x171717))
                .child(
                    view()
                        .h(px(48.0))
                        .border_b(px(1.0))
                        .border_color(border())
                        .px_4()
                        .justify_center()
                        .child(file_label("Files")),
                )
                .child(
                    scroll()
                        .flex_1()
                        .min_h(px(0.0))
                        .child(FileTree::new(files).render(selected, 0))
                        .child(
                            view()
                                .items_start()
                                .px_4()
                                .py_2()
                                .child(registry_link(registry)),
                        ),
                ),
        )
        .child(view().flex_1().min_w(px(0.0)).child(dynamic(move || {
            let file = &files[selected.get()];
            let language = if file.path.ends_with(".json") {
                "json"
            } else {
                "tsx"
            };
            view()
                .test_id("blocks-code-editor")
                .child(
                    view()
                        .h(px(48.0))
                        .border_b(px(1.0))
                        .border_color(border())
                        .px_4()
                        .flex_row()
                        .items_center()
                        .gap_2()
                        .child(if language == "tsx" {
                            view()
                                .size(px(16.0))
                                .items_center()
                                .justify_center()
                                .bg(rgb(0x454545))
                                .child(
                                    text("TS")
                                        .text_size(px(9.0))
                                        .font_weight(FontWeight::BOLD)
                                        .text_color(rgb(0xffffff)),
                                )
                        } else {
                            view().child(block_icon(FILE_ICON, 16.0))
                        })
                        .child(file_label(&file.path).flex_1().min_w(px(0.0)))
                        .child(CodeBlockCopyButton::new(file.content.clone())),
                )
                .child(
                    CodeBlock::new(
                        CodeBlockContent::new(file.content.clone())
                            .language(language)
                            .wrap(false)
                            .line_numbers(1)
                            .max_height(height - 50.0)
                            .focusable(true),
                    )
                    .surface()
                    .pl(px(12.0))
                    .bg(AdaptiveColor::TRANSPARENT)
                    .ring(px(0.0))
                    .rounded(px(0.0)),
                )
        })))
}
