use std::{env, fs, io, path::PathBuf};

#[path = "build/snippets.rs"]
mod snippets;

fn main() -> io::Result<()> {
    let out = PathBuf::from(env::var_os("OUT_DIR").expect("Cargo sets OUT_DIR"));
    // Generate identifiers once from the same table that drives the sidebar.
    println!("cargo:rerun-if-changed=src/docs_routes.in");
    macro_rules! docs_routes {
        ($($name:ident = $path:literal;)* $((DocsPage::$page:ident, $label:literal, $route:literal, $scroll:literal, $article:ident $(,)?),)*) => {
            concat!("web_articles! {", $("WebArticle", stringify!($page), " => ", stringify!($page), ", ", stringify!($article), ", ", stringify!($scroll), ";",)* "}")
        };
    }
    fs::write(out.join("articles.rs"), include!("src/docs_routes.in"))?;
    let mut gallery = snippets::Gallery::new(&out)?;
    println!("cargo:rerun-if-changed=src/gallery_examples.in");
    println!("cargo:rerun-if-changed=src/gallery_variants.in");
    macro_rules! gallery_examples {
        ($($page:ident $id:ident $factory:ident $label:literal => $render:path, $rust:literal, $rsx:literal;)*) => {{
            $(gallery.demo(stringify!($id), $rust, stringify!($render), $rsx)?;)*
        }};
    }
    macro_rules! gallery_variants {
        ($($page:ident $id:ident $title:literal => $module:path, $file:tt, $body:expr $(, rsx $rsx:literal)?;)*) => {{
            $(gallery.variant(stringify!($id), $file, stringify!($body), None $(.or(Some($rsx)))?)?;)*
        }};
    }
    include!("src/gallery_examples.in");
    include!("src/gallery_variants.in");
    for name in ["demo", "field", "disabled", "invalid", "button", "rtl"] {
        gallery.textarea(name)?;
    }
    println!("cargo:rerun-if-changed=src/tsx_examples.in");
    macro_rules! tsx_examples {
        ($($id:ident => $path:literal, $name:ident;)*) => {{
            $(gallery.check_pair(stringify!($id), $path)?;)*
        }};
    }
    include!("src/tsx_examples.in");
    gallery.charts()?;
    gallery.finish()
}
