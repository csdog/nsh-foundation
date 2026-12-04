# Android tagged frame calibration

This private prototype targets the NSH 0.7.0 source commit
`3f8ecd8b3c55ad6274c6babbf7ee55c4cd4ae359` and tree
`5872f508d1975f72a13e49004505a0f8f3ac049d`. The base control is
`apps/docs/tests/ui-baseline-frame-cadence.tsx` from nsh-foundation commit
`400fbb55c867e4a66c73583ed24b26f2c5c5f7f4`. It uses a real native long
press, an ordinary JS animation loop and the original eleven-cell ordinal
format. The private calibration control records the ordinal in a single
Canvas. It places the additional tag below those cells in the same
hardware drawing.

The API 35 test host substitutes one Vsync callback for the existing
one-shot JS animation callback and calls the same JNI frame handler.
The tag adds no explicit invalidation. Natural cadence still needs a
stock-versus-tagged comparison using the same Canvas control. It does not
change the native animation tick. The callback token can be stale when
the engine submits operations asynchronously. A decoded pixel tag or
a trace marker by itself is insufficient evidence.

## Runtime isolation

Use the exact Java source above and the Android 35 API. With the required
tools already available, compile the Java leg described in
`crates/xtask/src/android.rs:375`: compile the Android Java source tree
with Java 17 against the Android 35 platform jar, create the classes
jar, then run `d8 --min-api 26 --lib <android-35/android.jar>` into an
empty output directory. Retain a copy of the original source and the
private diff. The package build is not implemented by this prototype.

Stage only that new `classes.dex` in a new private
`<runtime>/android/dev`, alongside the stock 0.7.0 `lib/<abi>/libnsh.so`
with its original hash. Supply that private root through `NSH_RUNTIME`
only in a standalone non-Rust copy of `control/` outside this SDK
checkout. The stock CLI's
`test_android.rs:35` passes the runtime to `install_android_host`
and `android.rs:1280` copies the dex into the test APK. Verify the
APK's dex and JNI member hashes independently. Do not rely on the test
host cache, which tracks path, size and modification time. Keep the
normal SDK, app and baseline paths separate.

The stock CLI uses `com.longbridge.nsh.host` as its installed package.
A private work directory does not isolate that installation. Any later
live check must use a dedicated disposable owned API 35 emulator, pinned
owner/start tick/boot/device, a fresh work directory, and only the
single standalone control. Run neither a normal baseline nor a
product fixture on this private host. A nonzero 16-digit lowercase
hex `NSH_FRAME_CALIBRATION_NONCE` is passed by the declared test
environment. The private Java path requires a fresh API 35 development
test activity, the stock `app-<n>` directory name, a canonical
`ws://127.0.0.1:<port>/ws` endpoint and the exact calibration canvas ID.
Rotation, other configuration changes, relaunch and destruction cease
tagging. These checks limit accidental activation in the private APK.
They do not authenticate Android intent extras or the test endpoint.

The stock and tagged Java trees at `5a8e6fa` were compiled targeting
Java 17 against Android 35 revision 2 and converted with D8 8.6.17.
The isolated app tests and rendezvous have only been exercised offline.
A test APK has not been installed or run.

## Live evidence prerequisite

Reuse the existing protected-loopback Emulator controller preflight
(`preflight.py` SHA-256
`7d20c61377dc03430b5af898c4b818947c802ac09df83364d624c3bba23ce07c`).
Apply `preflight-rendezvous.patch` to a private copy only. The patch
hooks the already authenticated, owner-pinned, unscaled RGB888 stream.
It keeps the one RPC, 1.2-second deadline and 48-frame limit. It accepts
only the checked stock proto SHA and matching relevant binding fields.

Prepare each standalone project with
`python rendezvous.py --prepare /tmp/new-private-control`. This
generates a nonce and a test-only module. Use the same generated
Canvas fixture for the stock comparison with the ordinary SDK and
without `NSH_FRAME_CALIBRATION_NONCE`. For the tagged comparison use a
new prepared folder, set that environment variable to the new nonce,
and use the private runtime. Both runs require a dedicated owned emulator
and an explicit `nsh test calibration.test.ts --target android --device
emulator-5554` from the prepared project root. Neither run uses
guest screenrecord.

The Android host uses the same host-side `DirectoryAssets` mechanism
as the existing iOS recorder status. The test takes a normal full
host-side ready screenshot before the RPC, inside its private
`.nsh` directory. The screenshot's filename carries the nonce,
a per-test attempt and the native swatch position. It is diagnostic
readiness only. In NSH 0.7.0 the normal Android screenshot invalidates
the root and waits for a draw before PixelCopy. No screenshot is
requested after the RPC begins.

Run the existing private copied probe with its usual
`--owner-script`, `--manifest`, and `--authorized-capture-output`,
plus `--calibration-project /tmp/new-private-control`,
`--calibration-nonce <prepared nonce>`, and
`--stock-proto <checked installed emulator_controller.proto>`.
Put this directory on that process's `PYTHONPATH` for the optional
rendezvous module. The observer verifies a complete native ready PNG,
then publishes the separate attempt-specific status atomically after
receiving its first validated full RGB response and positive timestamp.
The two swatch anchors determine raw row order for this observation
without changing or storing derived images.

Readiness and the gRPC channel wait occur before the 1.2-second stream.
The test may call the unchanged native long press only by stream
start +350 ms. Python writes that budget into the generated session
module used by the TypeScript test. The same deadline applies to the
observer's measured post-link wall and monotonic clocks. The ready file
contains a pre-link stamp, so the test uses its own host wall clock to
reject late reads. The separate receipt records the actual post-link
stamps or a failure. The test's call stamp does not establish device DOWN.

The stock emulator stream can first wait 125 ms for an event before
forcing its first framebuffer read. The 350 ms handoff budgets that wait,
RGB transfer, and host polling within the 1.2-second RPC. The stock agent
holds for a nominal 500 ms plus its 100 ms extension. Reserving that
entire hold and 100 ms of postmark context after the 350 ms handoff
leaves 150 ms for scheduling, device dispatch, rendering, and sampling.
Actual frame delivery within that margin still has to be measured. The
test's post-gesture settling may finish after the RPC.

The observer requires white-to-yellow input and at least 100 ms of
subsequent yellow in the original host pre-copy and receive stamps.
A readiness, acknowledgement, sidecar timestamp or postmark failure
stops only the rendezvous. The original collector continues bounded,
rechecks emulator owner and transport, and archives its independently
validated original responses. It records the rendezvous failure
separately. A raw format, transport, or owner failure still rejects
the original capture. The elapsed host span does not establish guest
physical presentation.

Require each claimed raw tag to match one `NSH.C:<nonce>:<id>:<serial>`
paint receipt in the exact owned window. Check the callback ID against
the encompassing Choreographer traversal and the actual BLAST buffer
frame-number/VSync trace. Require the real app layer incarnation and
producer to resolve uniquely through the layer/buffer trace to a
non-dropped actual FrameTimeline surface row and a positive physical
display fence. Capture the app/view/gfx trace slices, FrameTimeline
and the layer/buffer transaction data needed for that join, subject
to what the pinned guest can expose. A missing source blocks the join. Reject trace loss, stale/repeated IDs, RenderNode
replays, clocks without bounded alignment, ambiguous layer generations,
tag/counter mismatch, and gaps in the chosen input interval. The
host transport timestamp is not guest presentation time. This
prototype does not implement the trace join or declare any sample
physically verified. A live stock control and live tagged control
would also be needed to measure whether the tag changes cadence.

Keep this calibration separate from unmodified Sheet footage and
ordinary baseline verification. A successful tagged control would
establish the observability of its own frames only.

The offline retention integration test operates on the exact checked
preflight with a fake transport. Set `NSH_CHECKED_PREFLIGHT` to the
original `preflight.py` before running the Python tests to include it.

## Optional owned Perfetto trace

This capture slice requires the existing, exclusively owned emulator
provisioning and ADB lease. A future runner may call the patched
`preflight.main(trace_lease=lease)` and supply `--trace-output` naming a new
sibling of the original RGB output. The lease must expose
`serial == "emulator-5554"`, `verify(owner)`, and
`run(argv, timeout=..., input=...)` returning a byte-oriented
`subprocess.CompletedProcess` for that serial. Direct invocation cannot
use the optional trace without that lease. Both original capture
identity checks and the Perfetto commands use that same lease. The
owner script still supplies the launcher PID/start tick, and the
controller discovery and endpoint are checked independently. This code
provisions no emulator, ADB server, or permissions.

The trace uses one six-second Perfetto session, with the named gfx/view
app atrace, frame buffer events, FrameTimeline, and active SurfaceFlinger
transactions. Keep the shell unprivileged. A ready receipt requires the
same owned API 35 userdebug boot, provider and category inventory,
immutable configuration and a successful `--background-wait` response
before the RGB stream. The reader checks that the whole planned 1.2-second
raw receive window fits the acknowledged trace lifetime. The owned
finalizer preserves the original trace even if packet inventory is
incomplete. The guest verifies the bounded Toybox byte reader before
starting Perfetto. Trace stdout is capped on the guest at the reported
size plus one, at most 32 MiB plus one byte. Size drift is rejected. The two recordings have separate receipts and retain the
same nonce and attempt. The inventory indicates payload types only.

The exact old Android run `46859448008` artifact `15594077912` advertised
the required providers. Its trace contains gfx/view scopes, BLAST
timestamps, graphics frame events and FrameTimeline. That trace did
not enable active transactions. Its registered transactions provider
does not establish usable transaction payloads on this or a future
boot. Android 15 initializes the transaction tracer only on non-user
builds with its normal tracing setting enabled. A missing capability
ends the paired experiment on that boot.

An offline lineage review needs more than the inventory:

- Match each raw nonce, serial and ordinal to exactly one tagged Canvas
  trace slice inside the owned main-thread traversal. Handle an actual
  Choreographer resync explicitly. Verify that the RenderThread BLAST
  event carries its frame number and the same VSync token. A repeated
  or stale token is insufficient.
- Decode the active transaction packets. Keep the originating app PID,
  per-transaction VSync token, exact layer ID and buffer/frame number.
  The transaction entry's compositor VSync field is a different
  value. Cross-check the queue and latch for the same layer incarnation.
  The FrameTracer buffer ID is only 32 bits. Match the full identity
  where available and reject ambiguous reuse. Pixel buffers and raw
  traces remain unmodified.
- Match an actual buffer surface entry to its unique actual physical
  display frame. Require a valid positive presentation interval.
  Android can substitute CPU completion for an invalid display fence
  and can emit a FrameTracer PRESENT_FENCE event from an HWC timestamp
  fallback. Reject fallback, dropped, foreign, stale, or ambiguous
  events and traces with error/loss/overwrite/discard in scope.
- Use the trace clock snapshots for normalized guest BOOTTIME
  nanoseconds. Transaction and FrameTracer raw packet clocks are
  MONOTONIC. Host pre-copy stamps are Unix microseconds, host receipt
  times are host monotonic nanoseconds. A later live attempt must
  preserve independent clock bounds outside the timed span. None of
  these host stamps is the guest's present time.
- Match the observed white-to-yellow change and measured subsequent
  coverage. The SDK test sends its touch directly to the owned Android
  view hierarchy. System InputDispatcher tracing alone cannot prove
  the test touch's DOWN.

Offline checks exercise the exact minimum configuration, read-only
lease ordering, capability and start failures, and preservation of
a trace with missing packet types. They do not establish permission
on the next guest, active transaction availability, matching tagged
draws, physical fences or clock alignment.
