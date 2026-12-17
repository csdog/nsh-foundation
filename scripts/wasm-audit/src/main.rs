use std::{collections::HashMap, env, fs, time::Instant};
use wasmparser::{KnownCustom, Linking, Parser, Payload, SymbolInfo};
fn compress(path: &str, publish: bool) {
    let data = fs::read(path).unwrap();
    for &quality in if publish { &[11][..] } else { &[8, 9, 11][..] } {
        let mut out = Vec::new();
        let params = brotli::enc::BrotliEncoderParams {
            quality,
            lgwin: 24,
            size_hint: data.len(),
            ..Default::default()
        };
        let start = Instant::now();
        brotli::BrotliCompress(&mut data.as_slice(), &mut out, &params).unwrap();
        let elapsed = start.elapsed();
        let mut back = Vec::new();
        brotli::BrotliDecompress(&mut out.as_slice(), &mut back).unwrap();
        assert_eq!(back, data);
        if publish {
            // Never expose a partial sidecar or change the content-hashed source.
            let temp = format!("{path}.br.{}.tmp", std::process::id());
            fs::write(&temp, &out).unwrap();
            fs::rename(temp, format!("{path}.br")).unwrap();
        }
        println!(
            "{} q{} {} bytes {:?} equal_sidecar={}",
            path,
            quality,
            out.len(),
            elapsed,
            fs::read(format!("{path}.br")).is_ok_and(|b| b == out)
        );
    }
}
// Retain the opcode stream but ignore operands changed by the splitter
// (function indices, table entries, relocated addresses). This is an
// estimate. Never assign an ambiguous sequence to an arbitrary symbol.
fn bodies(data: &[u8]) -> Vec<(Vec<u8>, String, usize)> {
    let mut list = vec![];
    let mut names = HashMap::new();
    let mut idx = 0;
    for payload in Parser::new(0).parse_all(data) {
        match payload.unwrap() {
            Payload::ImportSection(r) => {
                for item in r.into_imports() {
                    if matches!(item.unwrap().ty, wasmparser::TypeRef::Func(_)) {
                        idx += 1
                    }
                }
            }
            Payload::CodeSectionEntry(b) => {
                let mut v = Vec::new();
                let mut r = b.get_operators_reader().unwrap();
                let bytes = b.as_bytes();
                let start = b.range().start;
                while !r.eof() {
                    let pos = (r.original_position() - start) as usize;
                    r.read().unwrap();
                    v.push(bytes[pos]);
                    if matches!(bytes[pos], 0xfc..=0xfe) {
                        v.push(bytes[pos + 1]);
                    }
                }
                let size = bytes.len();
                list.push((v, idx, size));
                idx += 1;
            }
            Payload::CustomSection(c) => {
                if let KnownCustom::Linking(r) = c.as_known() {
                    for sub in r {
                        if let Linking::SymbolTable(symbols) = sub.unwrap() {
                            for sym in symbols {
                                if let SymbolInfo::Func {
                                    index,
                                    name: Some(n),
                                    ..
                                } = sym.unwrap()
                                {
                                    names.insert(index, n);
                                }
                            }
                        }
                    }
                }
            }
            _ => {}
        }
    }
    list.into_iter()
        .map(|(v, i, size)| (v, names.get(&i).unwrap_or(&"?").to_string(), size))
        .collect()
}
fn main() {
    let args: Vec<_> = env::args().skip(1).collect();
    match args.first().map(String::as_str) {
        Some("br" | "precompress") if args.len() > 1 => {
            for path in &args[1..] {
                compress(path, args[0] == "precompress")
            }
            return;
        }
        Some("map") if args.len() == 3 => {}
        _ => {
            eprintln!(
                "usage: audit-wasm (br|precompress) FILE... | audit-wasm map LINKED.wasm MAIN.wasm"
            );
            std::process::exit(2)
        }
    }
    let args = &args[1..];
    let packaged = fs::read(&args[1]).unwrap();
    for p in Parser::new(0).parse_all(&packaged) {
        if let Some((id, range)) = p.unwrap().as_section() {
            eprintln!("section {id}: {} bytes", range.end - range.start);
        }
    }
    let mut keys = HashMap::new();
    for (v, n, _) in bodies(&fs::read(&args[0]).unwrap()) {
        keys.entry(v)
            .and_modify(|name| *name = String::from("ambiguous"))
            .or_insert(n);
    }
    for (v, _, size) in bodies(&packaged) {
        let n = keys.get(&v).map(String::as_str).unwrap_or("unmatched");
        println!("{} {}", size, n);
    }
}
