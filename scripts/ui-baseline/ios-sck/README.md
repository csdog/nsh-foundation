# Simulator window capture calibration

The opt-in workflow exercises the stock macOS 15 runner's capture capability. It uses one iPhone 16 Pro Max on iOS 26.2 and a small native UIKit calibration app. It builds the ScreenCaptureKit recorder with the runner's selected Xcode and checks the resulting process's existing recording grant before accessing Simulator. If permission is unavailable, the expected runtime is missing, an unrelated Simulator is running, or the device window cannot be identified exactly, the run remains unverified.

The dedicated dispatch uses the existing UI baseline workflow.

```sh
gh workflow run ui-baseline.yml -R csdog/nsh-foundation \
  --ref diagnostic-ios-sck-permission-preflight \
  -f platform=ios -f mode=review -f case=ios-sck-window-calibration
```

The managed launcher asks Simulator to create the exact runtime and iPhone type in the account's default device set. It admits only the fresh UUID returned by that command. A precreation snapshot of existing UUID path hashes and the new local device.plist must agree with the device type, runtime, nonce-bound name, and Shutdown state before any boot or cleanup. An acquisition deadline leaves a separate 60-second cleanup interval. The helper responds to SIGTERM and SIGINT by beginning cleanup. After boot starts, the managed workflow proves the selected device with its exact UUID bootstatus, direct HOME command, and local device.plist. In cleanup it uses the retained UUID and preboot device.plist to confirm Shutdown before deleting the same device. It also checks that the device directory was removed. If creation fails without verifiable identity or the runner is forcibly terminated, the workflow leaves cleanup to the ephemeral runner.

The launcher owns one directly started Simulator GUI child. Only that child is eligible for termination, even if its window never appears. The window must be the only visible Simulator window and carry the unique calibration device name verbatim. The bundle and PID must match the child from the active Xcode. The image verifier uses hash-checked Pillow wheels from PyPI.

The launcher compiles its fixed guest bundle with the selected iOS Simulator SDK, installs it only on the fresh UUID, and verifies its app data container before using the guest’s files. It publishes a nonce-matched release in that container only after the original UUID screenshot and the first complete ScreenCaptureKit buffer both decode as the fresh nonce in the ready state. The native app draws 32 numbered grids paced by UIKit’s CADisplayLink. The archive retains the unmodified guest PNG, original active BGRA rows, sample and display timing, guest build and launch receipts, native callback timestamps, and Simulator creation and cleanup logs. The successful outcome is `calibration-only`. It requires at least 16 consecutive numbered original frames with gaps of at most 35 ms in both recorded clocks. The run produces no Carousel acceptance evidence or baseline assets.

If the managed Mac cannot show a uniquely owned Simulator window, check the window inventory with the compiled recorder’s `--simulator-windows` mode in a session that already has permission. A manual calibration can use an existing owned iPhone 16 Pro Max visible in that session. Serve the bundled `calibration.html` on loopback, open it with `?run=<eight hex digits>` on that UUID, run the recorder with the exact window ID, owner PID and title, and press the page’s start button after the tool reports ready. Use `verify_calibration.py` against the preserved originals and the two measured grid rectangles. Leave the hosted result unverified if the managed host could not perform those steps.

## Reuse after canonical iOS verification

The optional `warm_stock.py` helper is for a guarded `diagnostic-ios-sck-stock-warm` dispatch. Its caller must complete the required native verification on an exact stock UUID and upload the primary report before invoking it. Pass the upload action's artifact ID and SHA-256 output as `--artifact-id` and `--artifact-sha256`, the verified source and baseline SHAs as `--source` and `--baseline`, and the primary native report folder as `--canonical`. Use a separate new folder for `--output`.

The primary folder supplies `result.json`, the original selected and canonical device JSON/plist pairs, `workflow-canonical-verdict.json`, and `workflow-simulator-windows-before.json` from the same native job. The empty window observation is taken before the native command. Its verdict includes `job` and `runner_name` from `GITHUB_JOB` and `RUNNER_NAME`, alongside the existing run, workflow, device, result checksum and passing checkpoint receipt. The upload ID and digest bind the separate diagnostic to the workflow upload outputs. The helper does not download or authenticate an arbitrary artifact independently.

The optional capture adopts only the already-visible unique app/window whose selected Xcode bundle owns it. It admits one per-run calibration bundle after confirming that bundle is absent from the selected UUID. The existing original guest PNG and complete raw ScreenCaptureKit nonce check still gates release. Cleanup uses the original absence receipt, the same UUID and boot, an exact scoped installed-bundle record, and the original build hashes. If the app was installed but its data container could not be proved, the independently matched installed bundle can still be removed. Capture failures, cleanup failures, and successful cleanup have separate receipts. Warm verification reads the bounded original `guest-callbacks.json` beside the raw capture directory and verifies its hash against `calibration-proof.json` when that proof is present. Authenticate the diagnostic artifact's original archive digest before extracting it for offline verification. The helper leaves the stock guest OS, Simulator GUI process, and primary artifact untouched. If the GUI is missing, the optional probe stops before installation.

### Stock NSH native capability receipt

The fixed [standalone fixture](native-capability/) uses only TSX and the
shipped NSH v0.7.0 arm64 iOS development host. The protected
`diagnostic-ios-sck-stock-capability` branch must run it under
`.github/workflows/ui-baseline.yml`. That workflow is a separate integration.
Run the producer and optional recorder in one disposable GitHub-hosted job and authenticate the
first artifact separately. The producer requires these two official archives.

| Archive | SHA-256 |
| --- | --- |
| `nsh-macos-arm64.tar.gz` | `5b2e5385e09a65ed63b178a8dd9cef03a9dcab204d2efc942300e0c5baea3853` |
| `nsh-ios-macos-arm64.tar.gz` | `4d3a45bd7c4a85f464cd05de775ae3d5d01dcc3a8abdf167f93ba94fd230cb97` |

The producer uses only the fixed executable members and iOS component record.
It takes no workspace Rust crates. It validates an empty Simulator desktop,
captures the stock Shutdown receipt, invokes one native NSH test by that exact
UUID, then checks the new Booted receipt, guest HOME, the active Xcode's unique
already-visible Simulator window, the original one-case JUnit and the original
1320 × 2868 PNG. The PNG must show the fixture's stable color witness.
The stock NSH test opens the window without activating it. On the exact
admitted stock UUID, it installs the normal `com.longbridge.nsh.host` dev
app, terminates its process as needed, and leaves that app installed until
the runner is discarded. The later warm calibration manages only its separate
nonce-owned guest. The producer uses the existing screen-recording grant.

An earlier stock command timed out after reporting boot completion. A later
timeline reached stock host installation but did not record its exit before the
overall deadline. The private test PATH calls the actual macOS tools with
bounded waits and records only the tool stage, monotonic time and outcome. It
retains no command output or arguments from those tools. The stock host launch
uses its loopback WebSocket and the test's private temporary directory.

After preflight, the test runs once with 305–330 seconds available and reserves
35 seconds for the final proof inside the existing seven-minute workflow step.
Individual tool limits remain fixed. The primary invocation result is saved
before separate host process-group cleanup. If group signalling fails, only a
bounded stop of the direct supervisor is attempted, and optical calibration
stays unavailable. CoreSimulator manages the guest app and Simulator GUI
separately from the host process group.

```sh
python -B scripts/ui-baseline/ios-sck/native_capability.py \
  --cli-archive "$NSH_ARM64_ARCHIVE" --ios-archive "$NSH_IOS_ARM64_ARCHIVE" \
  --source "$PINNED_CAPABILITY_SOURCE" --output "$NATIVE_CAPABILITY"
```

Upload that original folder independently. Pass the resulting exact upload ID and
SHA-256 to `warm_stock.py --capability` in the same job while the proved boot and
window remain present. The recorder rechecks the exact window before installing
its ephemeral calibration guest and archives the verified capability originals
under `capability/`.

```sh
python -B scripts/ui-baseline/ios-sck/warm_stock.py \
  --capability "$NATIVE_CAPABILITY" --artifact-id "$ARTIFACT_ID" \
  --artifact-sha256 "$ARTIFACT_SHA256" --source "$PINNED_CAPABILITY_SOURCE" \
  --output "$OPTIONAL_CALIBRATION"
```

The capability artifact establishes the stock native test and its window. A
successful calibrator still requires the full original raw frames, independent
clock and geometry checks, and its original guest callback receipt. Carousel
foreground recoil needs separate evidence. The new standalone test and recorder
have yet to run together on a Mac.
