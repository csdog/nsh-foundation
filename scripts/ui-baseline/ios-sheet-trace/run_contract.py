import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

import prepare_sheet_host as platform

here = Path(__file__).resolve().parent
mock = """
#![allow(dead_code, non_snake_case)]
extern crate self as objc2_quartz_core;
extern crate self as log;
#[macro_export]
macro_rules! warn { ($($arg:tt)*) => { let _ = format_args!($($arg)*); } }
pub fn CACurrentMediaTime() -> f64 { 50.0 }
pub struct CADisplayLink;
impl CADisplayLink {
    pub fn timestamp(&self) -> f64 { 1.0 }
    pub fn targetTimestamp(&self) -> f64 { 2.0 }
}
pub struct Transform { pub m41: f64 }
pub struct CALayer;
impl CALayer {
    pub fn transform(&self) -> Transform { Transform { m41: 0.0 } }
    pub fn opacity(&self) -> f32 { 1.0 }
    pub unsafe fn presentationLayer(&self) -> Option<Box<Self>> { None }
}
"""
with TemporaryDirectory(prefix="nsh-ios-sheet-contract-", dir=os.environ.get("TEST_TMPDIR")) as tmp:
    source = Path(tmp) / "contract.rs"
    pinned = platform.verified_inputs(Path(sys.argv[1]), here / "nsh-0.7.0-sheet-motion-trace.patch")
    platform.prepare(Path(tmp), Path(tmp) / "project", Path("/resolve-test/cargo"), *pinned)
    module = (Path(tmp) / platform.SOURCE / "src/sheet_motion_trace.rs").read_text()
    source.write_text(mock + "\nmod production {\n" + module + (here / "contract_tests.rs").read_text() + "}\n")
    exe = Path(tmp) / "contract"
    subprocess.run([os.environ.get("RUSTC", "rustc"), "--test", "--edition=2024", "-Dwarnings", str(source), "-o", str(exe)],
                   check=True)
    subprocess.run([str(exe)], check=True)
