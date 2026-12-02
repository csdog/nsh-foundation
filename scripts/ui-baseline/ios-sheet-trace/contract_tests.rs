// Included only by the Linux contract runner. Runtime iOS APIs are mocked.
#[cfg(test)]
mod contract {
    use super::*;
    use std::sync::atomic::{AtomicUsize, Ordering};

    fn node(id: u32) -> Node {
        Node { id, address: id as usize + 0x100, scope: Scope { owner: 1, modal: 2, window: 3, scene: 4 } }
    }

    fn binding() -> Binding {
        Binding::new(node(1), &[node(2)], &[node(3)]).unwrap()
    }

    fn row(at: f64, presentation_before: Option<Pose>) -> Row {
        Row {
            clock: Clock { last_display: at - 0.01, target: at + 0.01, callback: at },
            read_ca: at + 0.001, model_after_ca: at + 0.002,
            presentation_before,
            model_after: Pose { panel_x: 3.0, panel_alpha: 0.9, overlay_alpha: 0.8 },
            changed: true,
        }
    }

    #[test]
    fn target_binding_rejects_ambiguous_missing_or_reused_nodes() {
        for scope in [
            Scope { window: 9, ..node(2).scope },
            Scope { modal: 9, ..node(2).scope },
            Scope { scene: 9, ..node(2).scope },
            Scope { owner: 9, ..node(2).scope },
        ] {
            assert!(Binding::new(node(1), &[Node { scope, ..node(2) }], &[node(3)]).is_none());
        }
        assert!(Binding::new(node(1), &[node(2),node(4)], &[node(3)]).is_none());
        assert!(Binding::new(node(1), &[node(2)], &[]).is_none());
        assert!(Binding::new(node(1), &[node(2)], &[node(2)]).is_none());
        assert!(Binding::new(node(1), &[Node { address: node(3).address, ..node(2) }], &[node(3)]).is_none());
    }

    #[test]
    fn binding_change_makes_any_preserved_frames_inconclusive() {
        let mut trace = Trace::new(binding(), 1.0);
        trace.push(binding(), row(1.1, None));
        let replacement = Binding::new(node(1), &[Node { address: 555, ..node(2) }], &[node(3)]).unwrap();
        trace.push(replacement, row(1.2, None));
        trace.finish(true, true, 2.0);
        assert_eq!(trace.status, Status::Inconclusive);
        assert_eq!(trace.rows.len(), 1);
    }

    #[test]
    fn duplicate_reordered_prepress_and_overlapping_reads_are_inconclusive() {
        let mut before = Trace::new(binding(), 2.0);
        before.push(binding(), row(1.9, None));
        assert_eq!(before.status, Status::Inconclusive);
        for other in [1.1, 1.0, 1.1001] {
            let mut trace = Trace::new(binding(), 1.0);
            trace.push(binding(), row(1.1, None));
            trace.push(binding(), row(other, None));
            assert_eq!(trace.status, Status::Inconclusive);
        }
    }

    #[test]
    fn ring_preserves_original_and_hard_caps_rows() {
        let mut trace = Trace::new(binding(), 1.0);
        for index in 0..=LIMIT {
            trace.push(binding(), row(1.1 + index as f64, None));
        }
        assert_eq!(trace.status, Status::Inconclusive);
        assert_eq!(trace.rows.len(), LIMIT);
        assert_eq!(trace.rows[0].clock.callback, 1.1);
    }

    #[test]
    fn missing_presentation_is_serialized_as_empty_fields() {
        let mut trace = Trace::new(binding(), 1.0);
        trace.push(binding(), row(1.1, None));
        assert_eq!(trace.rows[0].model_after.panel_x, 3.0);
        trace.finish(true, true, 1.5);
        let mut output = Vec::new();
        trace.write(&mut output, 1.5).unwrap();
        let text = String::from_utf8(output).unwrap();
        let fields: Vec<_> = text.lines().nth(3).unwrap().split(',').collect();
        assert_eq!(trace.status, Status::Complete);
        assert_eq!(fields.len(), 12);
        assert_eq!(&fields[6..9], &["", "", ""]);
        assert_eq!(fields[9], "3.000000000");
    }

    #[test]
    fn completion_needs_original_window_detachment_and_native_rows() {
        let mut empty = Trace::new(binding(), 1.0);
        empty.finish(true, true, 1.5);
        assert_eq!(empty.status, Status::Inconclusive);
        for (window, detach, done) in [(false, true, 1.5), (true, false, 1.5), (true, true, 1.0)] {
            let mut trace = Trace::new(binding(), 1.0);
            trace.push(binding(), row(1.1, None));
            trace.finish(window, detach, done);
            assert_eq!(trace.status, Status::Inconclusive);
        }
    }

    #[test]
    fn optional_runtime_switch_and_publication_never_overwrite() {
        static SERIAL: AtomicUsize = AtomicUsize::new(0);
        let room = std::env::temp_dir().join(format!("nsh-ios-mock-{}-{}", std::process::id(), SERIAL.fetch_add(1, Ordering::Relaxed)));
        std::fs::create_dir(&room).unwrap();
        assert!(!enabled());
        SESSION.with_borrow_mut(|session| *session = Some(Session { output: room.clone(), nonce: "fedcba9876543210fedcba9876543210".to_owned(), first_window: None, active: None, finished: false }));
        start(binding(), 1.0);
        assert!(super::binding().is_none());
        mark_window(3, 4);
        start(binding(), 1.0);
        assert!(super::binding().is_some());
        observe(binding(), row(1.1, None));
        observe(binding(), row(1.2, Some(Pose { panel_x: 3.0, panel_alpha: 0.9, overlay_alpha: 0.8 })));
        let path = room.join(format!("nsh-ios-sheet-trace-fedcba9876543210fedcba9876543210-{}.csv", std::process::id()));
        std::fs::write(&path, "prior run").unwrap();
        settle(3, 4, true);
        assert_eq!(std::fs::read_to_string(path).unwrap(), "prior run");
        assert!(!enabled());
        std::fs::remove_dir_all(room).unwrap();
    }
}
