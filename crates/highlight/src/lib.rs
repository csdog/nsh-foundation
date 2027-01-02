//! Code block tokenization and optional Web syntax loading.

use nsh_core::{
    element::palette,
    prelude::{ElementRef, Rgba},
};
use std::sync::OnceLock;

use syntect::{
    easy::HighlightLines, highlighting::ThemeSet, parsing::SyntaxSet, util::LinesWithEndings,
};

#[derive(PartialEq)]
pub struct Token {
    pub text: String,
    pub rgba: Option<u32>,
    pub dim: bool,
}

#[cfg(target_arch = "wasm32")]
static WEB_SYNTAXES: OnceLock<Option<SyntaxSet>> = OnceLock::new();

#[cfg(target_arch = "wasm32")]
type Highlight = fn(&str, &str, bool) -> Vec<Vec<Token>>;

#[cfg(target_arch = "wasm32")]
#[derive(Clone, Copy)]
pub struct Engine(pub nsh_core::prelude::Signal<Option<Highlight>>);

// The grammar decoder and all syntect references stay on the loader side
// of this boundary. A still-loading or unavailable engine leaves plain text.
#[cfg(target_arch = "wasm32")]
pub fn mount() -> nsh_core::prelude::AnyElement {
    use nsh_core::prelude::*;
    let Engine(engine) = use_context::<Engine>().expect("code block highlighter");
    spawn(async move {
        if WEB_SYNTAXES.get().is_none() {
            let bytes = nsh_core::runtime_data::load("syntaxes").await;
            WEB_SYNTAXES.get_or_init(|| {
                bytes.and_then(|bytes| syntect::dumps::from_uncompressed_data(&bytes).ok())
            });
        }
        if WEB_SYNTAXES.get().is_some_and(Option::is_some) {
            engine.set(Some(syntax));
        }
    });
    view().absolute().w(px(0.)).h(px(0.)).into_element()
}

#[cfg(target_arch = "wasm32")]
pub fn ready(
    language: &str,
    viewport: Option<ElementRef>,
    anchor: ElementRef,
) -> (impl Fn() -> bool + Copy + use<>, impl Fn() + Copy + use<>) {
    use nsh_core::prelude::*;

    let ready = signal(false);
    let needed = !language.is_empty() && language != "ansi";
    let busy = stored(false);
    let pending = stored(false);
    let check = move || {
        if !needed || ready.get_untracked() {
            return;
        }
        if busy.replace(true) {
            pending.replace(true);
            return;
        }
        spawn(async move {
            loop {
                next_frame().await;
                // Coalesce events up to this frame. A change during measurement
                // needs another sample even if scrolling has since stopped.
                pending.replace(false);
                if viewport.is_some()
                    && let Some(bounds) = anchor.measure().await
                    && (bounds.page.y.0 > window().height.0 + 24.0
                        || bounds.page.y.0 + bounds.frame.size.height.0 < -80.0)
                {
                    if pending.get() {
                        continue;
                    }
                    busy.replace(false);
                    return;
                }
                break;
            }
            ready.set(true);
        });
    };
    if needed && let Some(viewport) = viewport {
        // NSH reports viewport and content size changes here as well as offsets.
        nsh_core::element::watch_scroll(move || viewport.node(), move |_| check());
    }
    check();
    (move || ready.get(), check)
}

#[cfg(not(target_arch = "wasm32"))]
pub fn ready(
    _: &str,
    _: Option<ElementRef>,
    _: ElementRef,
) -> (impl Fn() -> bool + Copy + use<>, impl Fn() + Copy + use<>) {
    (|| true, || {})
}

// Keep the final newline so multiline grammars see the same input as in
// the expanded block. Copy and export still use the complete source.
pub fn prefix(source: &str, limit: Option<usize>) -> &str {
    match limit {
        None => source,
        Some(0) => "",
        Some(n) => source
            .match_indices('\n')
            .nth(n - 1)
            .map_or(source, |(i, _)| &source[..=i]),
    }
}

pub fn syntax(source: &str, language: &str, dark: bool) -> Vec<Vec<Token>> {
    #[cfg(not(target_arch = "wasm32"))]
    static SYNTAXES: OnceLock<SyntaxSet> = OnceLock::new();
    static THEMES: OnceLock<ThemeSet> = OnceLock::new();

    #[cfg(not(target_arch = "wasm32"))]
    let grammars = SYNTAXES.get_or_init(two_face::syntax::extra_newlines);
    #[cfg(target_arch = "wasm32")]
    let Some(grammars) = WEB_SYNTAXES.get().and_then(Option::as_ref) else {
        return Vec::new();
    };
    let Some(grammar) = grammars.find_syntax_by_token(language) else {
        return Vec::new();
    };
    let themes = THEMES.get_or_init(ThemeSet::load_defaults);
    let theme_name = if dark {
        "base16-ocean.dark"
    } else {
        "InspiredGitHub"
    };
    let mut parser = HighlightLines::new(grammar, &themes.themes[theme_name]);
    LinesWithEndings::from(source)
        .map(|line| {
            let mut tokens: Vec<Token> = Vec::new();
            for (style, text) in parser.highlight_line(line, grammars).unwrap_or_default() {
                let text = text.trim_end_matches(['\r', '\n']);
                if text.is_empty() {
                    continue;
                }
                let c = style.foreground;
                let rgba = Some(u32::from_be_bytes([c.r, c.g, c.b, c.a]));
                // Each run becomes a text node. Only foreground is rendered.
                if let Some(last) = tokens.last_mut().filter(|last| last.rgba == rgba) {
                    last.text.push_str(text);
                } else {
                    tokens.push(Token {
                        text: text.to_owned(),
                        rgba,
                        dim: false,
                    });
                }
            }
            tokens
        })
        .collect()
}

#[derive(Default)]
struct Ansi {
    color: Option<u32>,
    dim: bool,
}

impl Ansi {
    fn line(&mut self, mut line: &str) -> Vec<Token> {
        static COLORS: OnceLock<[u32; 8]> = OnceLock::new();
        let colors = COLORS.get_or_init(|| {
            [
                palette::NEUTRAL.shade(600),
                palette::RED.shade(600),
                palette::GREEN.shade(700),
                palette::YELLOW.shade(700),
                palette::BLUE.shade(600),
                palette::FUCHSIA.shade(700),
                palette::CYAN.shade(700),
                palette::NEUTRAL.shade(500),
            ]
            .map(|color| u32::from(Rgba::from(color)))
        });
        let mut tokens = Vec::new();
        let mut push = |text: &str, state: &Ansi| {
            if !text.is_empty() {
                tokens.push(Token {
                    text: text.to_owned(),
                    rgba: state.color,
                    dim: state.dim,
                });
            }
        };
        while let Some((before, sequence)) = line.split_once("\x1b[") {
            push(before, self);
            let Some((codes, rest)) = sequence.split_once('m') else {
                push(sequence, self);
                return tokens;
            };
            for code in codes.split(';').map(|part| part.parse().unwrap_or(0)) {
                match code {
                    0 => *self = Self::default(),
                    2 => self.dim = true,
                    22 => self.dim = false,
                    30..=37 => self.color = Some(colors[code - 30]),
                    39 => self.color = None,
                    90..=97 => self.color = Some(colors[code - 90]),
                    _ => {}
                }
            }
            line = rest;
        }
        push(line, self);
        tokens
    }
}

pub fn ansi(source: &str) -> Vec<Vec<Token>> {
    let mut state = Ansi::default();
    source.split('\n').map(|line| state.line(line)).collect()
}

pub fn strip_ansi(source: &str) -> String {
    ansi(source)
        .into_iter()
        .map(|line| line.into_iter().map(|token| token.text).collect::<String>())
        .collect::<Vec<_>>()
        .join("\n")
}

#[cfg(test)]
mod performance_tests {
    use super::*;

    #[test]
    fn folded_source_keeps_line_endings() {
        let source = "α\r\nβ\nγ";
        assert_eq!(prefix(source, Some(0)), "");
        assert_eq!(prefix(source, Some(1)), "α\r\n");
        assert_eq!(prefix(source, Some(2)), "α\r\nβ\n");
        assert_eq!(prefix(source, Some(5)), source);
        assert_eq!(prefix(source, None), source);
    }

    #[cfg(not(target_arch = "wasm32"))]
    #[test]
    fn syntax_runs_preserve_visible_text() {
        let source = "fn main() { let value = 42; }";
        for dark in [true, false] {
            let lines = syntax(source, "rust", dark);
            let row = &lines[0];
            assert_eq!(
                row.iter().map(|t| t.text.as_str()).collect::<String>(),
                source
            );
            assert!(row.len() > 1);
            assert!(row.windows(2).all(|pair| pair[0].rgba != pair[1].rgba));
        }
    }
}
