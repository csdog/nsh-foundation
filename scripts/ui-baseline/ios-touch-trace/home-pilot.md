# iOS Carousel Home XCUITest feasibility pilot

`NSHHomeInterruptionTests.swift` is an independent UI test source for a disposable iOS Simulator UI testing target. It expects Native Shell's separately launched `com.longbridge.nsh.host` to provide the touch; the sidecar issues the Home action and samples application state. It sends no touch-up and never calls `launch()` or `terminate()`.

## Local startup

1. Use a booted simulator with an explicit UDID. Put the source in a small, separate Xcode UI testing target, with no automatic launch or reinstall of the NSH target app. Keep the test runner and any Xcode-required placeholder app's bundle IDs distinct from `com.longbridge.nsh.host`. Use the same simulator device instance for NSH and XCUITest. Confirm Xcode did not clone the simulator or replace the installed NSH development host.
2. Start a host-only HTTP coordinator bound to `127.0.0.1` and reserve a fresh port and a randomly generated 32-character lowercase hex run ID. Pass them as `NSH_HOME_PILOT_PORT` and `NSH_HOME_PILOT_RUN_ID` in the *test runner* environment via the scheme/test plan or generated `xctestrun` supported by the installed Xcode. Confirm this runner can reach the loopback service before using an NSH fixture. Direct simulator network access and any local-network permission requirements need a Mac smoke test.
3. Build the disposable target with `xcodebuild build-for-testing -scheme <sidecar> -destination "platform=iOS Simulator,id=$UDID" -derivedDataPath <temp>`. Start the built test with `xcodebuild test-without-building -xctestrun <file> -destination "platform=iOS Simulator,id=$UDID" -parallel-testing-enabled NO -resultBundlePath <new-result>`. Restrict it to this single XCTest. Start the probe once the NSH build is ready. The probe waits up to 30 seconds for the running NSH host to be foregrounded. Verify that startup leaves the independently built NSH process and its dev-test connection intact.
4. From an isolated NSH checkout use [`prepare_host.py`](prepare_host.py) with an opt-in Carousel fixture. Reuse recorder readiness and held screenshots from `ui-baseline.native.ts` in separate ordinary-lift and interruption cases. The ordinary control sends `app.drop()` on the chosen sub-half-page trajectory. The interruption case holds the same trajectory, captures the held frame, and waits in the host-side test VM for completion. It needs a separate branch from the existing iOS gesture helper's unconditional `finally { await app.drop(); }`. The default fixture has yet to implement this handshake.

## Coordinator contract

All paths are under `/v1/pilot/<run-id>`. The coordinator is external to both apps and keeps its own ordered log.

| Request | Response and conditions |
| --- | --- |
| `POST /events` | Record the JSON observation and the Mac monotonic receive time, then return HTTP 204. Require the active run and a single sidecar observer PID. Reject out-of-order stages and any attempt to activate before a resume permit. |
| `GET /permit/interrupt` | Return HTTP 204 while pending. Return HTTP 200 with exact UTF-8 body `interrupt` once `armed`, the recorder and held screenshot are confirmed, and a complete native trace prefix shows a matching UIKit began and moved in the target Carousel with no terminal or takeover to that point. |
| `GET /permit/resume` | Return HTTP 204 while pending. Return HTTP 200 with exact UTF-8 body `resume` only after observing the Home request, actual background for the expected NSH process/scene, and after preserving the pre-resume raw evidence. A missing cancellation callback is a negative/inconclusive diagnostic, and must not be promoted merely because resumption succeeds. |

The sidecar requires `runningForeground` through the Home request. After Home it requires `runningBackground` or `runningBackgroundSuspended`, reports samples over at least 0.40 seconds, and checks background again immediately before the only call to `activate()`. Polls are point observations. Host/scene observations and continuous recording cover transitions the polls may miss. A state change, unexpected response, timeout or missing marker stops the trial. If a failed trial leaves the app backgrounded, collect the logs and mark it unverified before manually recovering it.

## Independent lifecycle and PID evidence

- The sidecar reports its observer PID. The patched NSH host writes the target PID and window/scene identities to separate touch and scene traces. The scene trace records the lifecycle of the original standalone host window on the same Core Animation observation clock. Preserve both traces before and after resume.
- Run `verify_phases.py` on the original lift and interruption traces with the same fixture coordinates. Pass the original interruption scene trace with `--scene` to require the same PID, window, and scene across activation. The Home sidecar report separately records Home, background samples and the activation permit. Apple documents that `activate()` can launch a target that died before the call.
- Preserve original video/PTS plus before, held and resumed Carousel images. Visually check that the system Home screen appeared and the resumed Carousel is on the first slide with Previous disabled. Retain clock domains separately unless a clock comparison establishes a join. The Home screen can cover the return animation, so a confirmed cancellation does not establish captured animation frames.
- The Mac run must first establish that XCUITest and an external `nsh test` host can coexist and that Home cancels NSH's app-directed held touch. If XCTest replaces the app, clones the device, changes the PID/window, or cannot preserve the development connection, this experiment is unverified. No real simulator test was performed while drafting this source.

Apple [system Home](https://developer.apple.com/documentation/xcuiautomation/xcuidevice/button/home), [application activation semantics](https://developer.apple.com/documentation/xcuiautomation/xcuiapplication/activate()), and [command-line test setup](https://developer.apple.com/library/archive/technotes/tn2339/_index.html).
