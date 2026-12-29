//! Type-check the exact code the reader copies, in isolated modules.
//! Run with cargo check -p docs --test snippets --features check-snippets.
#![cfg(feature = "check-snippets")]
#![allow(dead_code, non_snake_case, unused_imports, unused_braces)]
include!(concat!(env!("OUT_DIR"), "/snippets/check.rs"));
