use std::{env, fs, io, path::PathBuf};

fn main() -> io::Result<()> {
    let out = PathBuf::from(env::var_os("OUT_DIR").expect("Cargo sets OUT_DIR"));
    if env::var("CARGO_CFG_TARGET_OS").as_deref()==Ok("ios") {
        use std::process::Command;
        let sdk=Command::new("xcrun").args(["--sdk","iphonesimulator","--show-sdk-path"]).output()?;
        let obj=out.join("probe.o");
        assert!(Command::new("xcrun").args(["--sdk","iphonesimulator","clang","-arch","arm64","-isysroot",String::from_utf8_lossy(&sdk.stdout).trim(),"-mios-simulator-version-min=15.0","-fobjc-arc","-c","probe.m","-o"]).arg(&obj).status()?.success());
        assert!(Command::new("ar").arg("rcs").arg(out.join("libpreviewprobe.a")).arg(obj).status()?.success());
        println!("cargo:rustc-link-search=native={}",out.display());
        println!("cargo:rustc-link-lib=static=previewprobe");
        println!("cargo:rustc-link-lib=framework=QuartzCore");
        println!("cargo:rustc-link-lib=framework=UIKit");
    }
    // Generate identifiers once from the same table that drives the sidebar.
    println!("cargo:rerun-if-changed=src/docs_routes.in");
    macro_rules! docs_routes {
        ($($name:ident = $path:literal;)* $((DocsPage::$page:ident, $label:literal, $route:literal, $scroll:literal, $article:ident $(,)?),)*) => {
            concat!("web_articles! {", $("WebArticle", stringify!($page), " => ", stringify!($page), ", ", stringify!($article), ", ", stringify!($scroll), ";",)* "}")
        };
    }
    fs::write(out.join("articles.rs"), include!("src/docs_routes.in"))?;
    let examples = PathBuf::from("src/examples");
    for (name, source, dependency, module) in [
        (
            "code_block",
            "code_block_examples/mod.rs",
            "code_block_examples/fixtures.rs",
            "fixtures",
        ),
        (
            "trace",
            "trace_examples/mod.rs",
            "trace_examples/replay.rs",
            "replay",
        ),
        (
            "typography",
            "typography_examples/mod.rs",
            "typography_examples/story.rs",
            "story",
        ),
        (
            "input",
            "input_examples/mod.rs",
            "field_examples/mod.rs",
            "field_examples",
        ),
        (
            "input_group",
            "input_group_examples/mod.rs",
            "kbd_examples/mod.rs",
            "kbd_examples",
        ),
        (
            "toggle_group",
            "toggle_group_examples/mod.rs",
            "toggle_examples/mod.rs",
            "toggle_examples",
        ),
        (
            "tooltip",
            "tooltip_examples/mod.rs",
            "toggle_examples/mod.rs",
            "toggle_examples",
        ),
    ] {
        let source = examples.join(source);
        let dependency = examples.join(dependency);
        println!("cargo:rerun-if-changed={}", source.display());
        println!("cargo:rerun-if-changed={}", dependency.display());
        let source = fs::read_to_string(source)?;
        let inline = format!("mod {module} {{\n{}\n}}\n", fs::read_to_string(dependency)?);
        let declaration = format!("mod {module};");
        let bundled = if source.contains(&declaration) {
            source.replacen(&declaration, &inline, 1)
        } else {
            format!(
                "{inline}{}",
                source.replacen(
                    &format!("use super::{module}::"),
                    &format!("use self::{module}::"),
                    1
                )
            )
        };
        fs::write(out.join(format!("{name}.rs")), bundled)?;
    }
    Ok(())
}
