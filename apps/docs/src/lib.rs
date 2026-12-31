//! Native Shell component gallery and Web entry point.

// Keep the special routes alongside the generated article table. Expand
// before native_module so NSH sees a separate registration per boundary.
macro_rules! web_articles {
    ($($articles:tt)*) => {
        web_screens! {
            WebDesigner => DocsPage::Create,
            WebTypeset => DocsPage::Typeset,
            WebBlocks => DocsPage::Blocks(_),
            WebCharts => DocsPage::Charts(_) | DocsPage::ChartPreview(_),
            @ $($articles)*
        }
    };
}

mod blocks;
mod demo_source;
mod docs;
mod examples;
mod gallery_colors;
pub mod native_examples;
mod native_variants;
mod tsx_examples;

use nsh_core::prelude::*;

macro_rules! web_screens {
    ($($screens:tt)*) => {
        native_examples::with_gallery_bindings! { ($($screens)*) }
    };
}

macro_rules! register_gallery {
    ($($example:ident,)* @ ($($special:ident => $pattern:pat,)* @ $($component:ident => $page:ident, $article:ident, $scroll:literal;)*)) => {
        #[native_module("nsh-foundation/native")]
        fn native(registry: &mut Registry) {
            registry.register::<App>();
            registry.register::<WebGallery>();
            registry.register::<docs::WebSearch>();
            registry.register::<components::code_block::CodeBlockHighlighter>();
            $(registry.register::<docs::$component>();)*
            $(registry.register::<docs::$special>();)*
            registry.register::<native_variants::GalleryVariant>();
            components::tsx::register(registry);
            components::context_menu::tsx::register(registry);
            components::drawer::tsx::register(registry);
            components::avatar::tsx::register(registry);
            components::badge::tsx::register(registry);
            components::button::tsx::register(registry);
            components::switch::tsx::register(registry);
            components::textarea::tsx::register(registry);
            $(registry.register::<native_examples::bindings::$example>();)*
            register_assets(registry);
        }

    };
}

include!(concat!(env!("OUT_DIR"), "/articles.rs"));

fn register_assets(registry: &mut Registry) {
    use nsh_core::platform::Os;
    // The web entry imports the preview fonts with the pages that use them.
    // Geist and Geist Mono are also used by the surrounding gallery.
    let files: &'static [nsh_core::element::AssetFile] = assets!();
    for file in files {
        // The packager reads the app icon from nsh.json. Hugeicons data URIs
        // are already embedded by include_str! in the Create renderer.
        if file.uri == "asset:/@docs/favicon.png"
            || (file.uri.contains("/create-icons/hugeicons/") && file.uri.ends_with(".uri"))
        {
            continue;
        }
        let one = std::slice::from_ref(file);
        if file.uri == "asset:/@docs/tray.png" {
            registry.assets_for(&[Os::Linux, Os::Windows], one);
        } else if file.uri.contains("/create-fonts/")
            && file.uri.ends_with(".woff2")
            && !file.uri.ends_with("/geist.woff2")
            && !file.uri.ends_with("/geist-mono.woff2")
        {
            registry.assets_for(
                &[Os::Ios, Os::Android, Os::MacOs, Os::Linux, Os::Windows],
                one,
            );
        } else {
            registry.assets(one);
        }
    }
}

/// The gallery's Rust entry point.
#[component]
pub fn App() -> impl IntoElement {
    docs::page()
}

#[derive(Clone, PartialEq, Props)]
pub struct WebGalleryProps {
    /// Inline example supplied on demand by the Web entry.
    pub example: Prop<Option<Slot>>,
}

#[derive(Clone, PartialEq, Event)]
pub enum WebGalleryEvent {
    /// The selected example ID, or an empty ID to unmount the player.
    #[args(id)]
    RunTsx(SharedString),
}

#[derive(Clone)]
pub(crate) struct TsxRunner {
    selected: Signal<Option<&'static str>>,
    slot: Prop<Option<Slot>>,
    scope: Scope<WebGalleryEvent>,
}

/// Web entry for the Rust router and the currently active TSX example.
#[component]
pub fn WebGallery(props: WebGalleryProps, cx: Scope<WebGalleryEvent>) -> impl IntoElement {
    provide_context(TsxRunner {
        selected: signal(None),
        slot: props.example,
        scope: cx,
    });
    docs::page()
}
