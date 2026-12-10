use std::{env, fs, io, path::PathBuf};

fn main() -> io::Result<()> {
    let out = PathBuf::from(env::var_os("OUT_DIR").expect("Cargo sets OUT_DIR"));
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
            "trace_examples.rs",
            "trace_examples/replay.rs",
            "replay",
        ),
        (
            "typography",
            "typography_examples.rs",
            "typography_examples/story.rs",
            "story",
        ),
        (
            "input",
            "input_examples.rs",
            "field_examples.rs",
            "field_examples",
        ),
        (
            "input_group",
            "input_group_examples.rs",
            "kbd_examples.rs",
            "kbd_examples",
        ),
        (
            "toggle_group",
            "toggle_group_examples.rs",
            "toggle_examples.rs",
            "toggle_examples",
        ),
        (
            "tooltip",
            "tooltip_examples.rs",
            "toggle_examples.rs",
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
    for (path, renderers) in [
        (
            "src/docs/charts.rs",
            &[
                "interactive_area",
                "daily_interactive",
                "area_example",
                "bar_example",
                "line_example",
                "pie_example",
                "radial_example",
            ][..],
        ),
        (
            "src/docs/charts/detail.rs",
            &["radar_example", "tooltip_example"][..],
        ),
    ] {
        println!("cargo:rerun-if-changed={path}");
        // Match the same function boundaries in Windows and Unix checkouts.
        let source = fs::read_to_string(path)?.replace("\r\n", "\n");
        for renderer in renderers {
            // rustfmt keeps module-level function braces on their own lines.
            let header = format!("\nfn {renderer}(");
            let definition = source
                .split_once(&header)
                .and_then(|(_, body)| body.split_once("\n}\n"))
                .map(|(body, _)| format!("{}{}\n}}\n", header.trim_start(), body))
                .ok_or_else(|| io::Error::other(format!("missing {renderer} in {path}")))?;
            fs::write(out.join(format!("{renderer}.rs")), definition)?;
        }
    }
    Ok(())
}
