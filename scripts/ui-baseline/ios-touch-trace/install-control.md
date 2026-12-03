# Prebuilt iOS dev-host installer control

The manually dispatched `ios-host-install-control` case uses the
`baseline-ios-host-install-control` branch, `platform=ios`, and `mode=motion`.
It runs only on the hosted `macos-15` job and selects the single matching
stopped iPhone 16 Pro Max on iOS 26.2. The regular baseline planner is skipped.

The public [Native Shell v0.7.0 release](https://github.com/longbridge/nsh/releases/tag/v0.7.0)
ships a simulator development executable of 54,463,328 bytes. The control
verifies the release archive and that executable independently. In a
temporary directory it uses the same executable path and essential iOS
`Info.plist` fields as pinned [NSH packaging](https://docs.rs/crate/nsh-cli/0.7.0/source/src/run.rs).
The diagnostic has its own bundle ID and an ad-hoc signature. The report
records raw and signed executable hashes, sizes, installed identity, and
logical bundle bytes. Its pre-sign payload is 54,464,571 bytes.

The job performs a single bounded 180-second install. It records original
stdout and stderr, process exit and duration, simulator inventories, and
targeted installer logs. A timeout remains unverified even if the app later
becomes visible. No app is launched, no gestures are sent, and no host is
compiled. Cleanup only uninstalls the diagnostic ID after proving it was
absent before the request and present afterward. It shuts down the device
it booted, without erasing or deleting that device.

A successful control confirms that this runner can install the official
dev host. The official prebuilt executable and the distinct diagnostic ID
differ from the patched Carousel host and its install identity. The device
also spends less time booted before install. The control does not establish
that the patched binary launches or that the presentation sampler runs.
