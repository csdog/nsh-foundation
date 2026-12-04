import AppKit
import CoreFoundation
import CoreGraphics
import CoreMedia
import CoreVideo
import CryptoKit
import Darwin
import Foundation
import ScreenCaptureKit

struct CaptureError: LocalizedError {
    let message: String
    var errorDescription: String? { message }
}

func require(_ condition: Bool, _ message: String) throws {
    if !condition { throw CaptureError(message: message) }
}

let simulatorBundle = "com.apple.iphonesimulator"
let deviceName = "iPhone 16 Pro Max"
let managedPrefix = "NSH SCK Calibration "
let iphoneDeviceType = "com.apple.CoreSimulator.SimDeviceType.iPhone-16-Pro-Max"
let sampleLimit = 120
let byteLimit = 512 * 1024 * 1024

struct Request {
    let udid: String
    let runtime: String
    let windowID: UInt32
    let pid: Int32
    let title: String
    let run: String
    let output: URL
    let managed: Bool
    let warmStock: Bool
    let displayInclusion: Bool

    init(_ args: [String], managed: Bool = false, warmStock: Bool = false, displayInclusion: Bool = false) throws {
        let usage = "CaptureSimulator UUID RUNTIME WINDOW_ID SIMULATOR_PID EXACT_TITLE NONCE OUTPUT_DIR"
        try require(args.count == 7, usage)
        guard let uuid = UUID(uuidString: args[0]),
              let wid = UInt32(args[2]), wid > 0, let pid = Int32(args[3]), pid > 0 else {
            throw CaptureError(message: usage)
        }
        try require(args[1].range(of: #"^com\.apple\.CoreSimulator\.SimRuntime\.iOS-[0-9]+(-[0-9]+)+$"#,
                                 options: .regularExpression) != nil, "Specify the exact iOS runtime")
        try require(!args[4].isEmpty && args[5].range(of: #"^[0-9a-f]{8}$"#,
                    options: .regularExpression) != nil, "Specify the exact window title and eight-digit nonce")
        self.udid = uuid.uuidString
        self.runtime = args[1]
        self.windowID = wid
        self.pid = pid
        self.title = args[4]
        self.run = args[5]
        self.managed = managed || warmStock
        self.warmStock = warmStock
        try require(!displayInclusion || warmStock, "Display inclusion requires a warm stock calibration")
        self.displayInclusion = displayInclusion
        self.output = URL(fileURLWithPath: args[6], isDirectory: true).standardizedFileURL
    }
}

func digest(_ bytes: Data) -> String {
    SHA256.hash(data: bytes).map { String(format: "%02x", $0) }.joined()
}

func box(_ rect: CGRect) -> [Double] {
    [rect.origin.x, rect.origin.y, rect.width, rect.height].map { Double($0) }
}

@discardableResult
func simctl(_ args: [String], _ label: String, _ output: URL) throws -> Data {
    let stdout = output.appendingPathComponent(label + ".stdout")
    let stderr = output.appendingPathComponent(label + ".stderr")
    try Data().write(to: stdout, options: .withoutOverwriting)
    try Data().write(to: stderr, options: .withoutOverwriting)
    let out = try FileHandle(forWritingTo: stdout)
    let err = try FileHandle(forWritingTo: stderr)
    defer { try? out.close(); try? err.close() }
    let child = Process()
    child.executableURL = URL(fileURLWithPath: "/usr/bin/xcrun")
    child.arguments = ["simctl"] + args
    child.standardOutput = out
    child.standardError = err
    let exited = DispatchSemaphore(value: 0)
    child.terminationHandler = { _ in exited.signal() }
    try child.run()
    let expired = exited.wait(timeout: .now() + 8) == .timedOut
    if expired {
        if child.isRunning { child.terminate() }
        if exited.wait(timeout: .now() + 1) == .timedOut && child.isRunning {
            Darwin.kill(child.processIdentifier, SIGKILL)
        }
        throw CaptureError(message: "The owned simulator command exceeded its deadline: " + label)
    }
    try require(child.terminationStatus == 0, "Owned simulator command failed: " + label)
    return try Data(contentsOf: stdout)
}

func proveSimulator(_ request: Request, stage: String) throws -> String {
    let hostHome = FileManager.default.homeDirectoryForCurrentUser.resolvingSymlinksInPath()
    let deviceFolder = hostHome.appendingPathComponent("Library/Developer/CoreSimulator/Devices")
        .appendingPathComponent(request.udid)
    let owned = deviceFolder.appendingPathComponent("data")
    let home = try simctl(["getenv", request.udid, "HOME"], stage + "-home", request.output)
    let guestHome = String(decoding: home, as: UTF8.self).trimmingCharacters(in: .newlines)
    try require(guestHome == owned.path && owned.resolvingSymlinksInPath().path == owned.path,
                "The selected UUID has a different Simulator HOME")
    if request.managed {
        let path = deviceFolder.appendingPathComponent("device.plist")
        let values = try path.resourceValues(forKeys: [.fileSizeKey, .isRegularFileKey])
        try require(path.resolvingSymlinksInPath().path == path.path && values.isRegularFile == true
                    && (1...65_536).contains(values.fileSize ?? 0), "Invalid owned device.plist path or size")
        let data = try Data(contentsOf: path)
        try require((1...65_536).contains(data.count), "Invalid owned device.plist size")
        guard let properties = try PropertyListSerialization.propertyList(from: data, format: nil)
                as? [String: Any] else {
            throw CaptureError(message: "The owned device.plist is not a property dictionary")
        }
        let expectedName = request.warmStock ? deviceName : managedPrefix + request.run
        try require(properties["UDID"] as? String == request.udid
                    && properties["name"] as? String == expectedName
                    && request.title == expectedName
                    && properties["runtime"] as? String == request.runtime
                    && properties["deviceType"] as? String == iphoneDeviceType
                    && properties["state"] as? Int == 3 && properties["isDeleted"] as? Bool == false,
                    "The local device.plist is not the expected booted Simulator")
        try data.write(to: request.output.appendingPathComponent(stage + "-device.plist"), options: .withoutOverwriting)
        return guestHome
    }
    let inventory = try simctl(["list", "-j", "devices", "booted"], stage + "-inventory", request.output)
    guard let json = try JSONSerialization.jsonObject(with: inventory) as? [String: Any],
          let devices = json["devices"] as? [String: [[String: Any]]] else {
        throw CaptureError(message: "Invalid CoreSimulator inventory")
    }
    let matching = devices.flatMap { runtime, entries in
        entries.filter { $0["udid"] as? String == request.udid }.map { (runtime, $0) }
    }
    try require(matching.count == 1, "Expected one exact simulator UUID")
    let (runtime, device) = matching[0]
    try require(runtime == request.runtime && device["name"] as? String == deviceName
                && device["state"] as? String == "Booted" && device["isAvailable"] as? Bool == true
                && device["dataPath"] as? String == owned.path,
                "The selected UUID is not the expected booted Simulator in this account")
    return guestHome
}

@MainActor
func findWindow(_ request: Request) async throws -> (SCWindow, [SCDisplay]) {
    let inventory = try await SCShareableContent.excludingDesktopWindows(true, onScreenWindowsOnly: true)
    let matches = inventory.windows.filter {
        $0.windowID == request.windowID && $0.owningApplication?.processID == request.pid
            && $0.owningApplication?.bundleIdentifier == simulatorBundle && $0.title == request.title
    }
    try require(matches.count == 1, "No unique on-screen Simulator window matches the explicit identity")
    return (matches[0], request.displayInclusion ? inventory.displays : [])
}

func copyOriginalBGRA(_ image: CVPixelBuffer, width: Int, height: Int) throws -> Data {
    let rowBytes = width * 4
    let stride = CVPixelBufferGetBytesPerRow(image)
    try require(CVPixelBufferGetWidth(image) == width && CVPixelBufferGetHeight(image) == height
                && stride >= rowBytes && CVPixelBufferGetPixelFormatType(image) == kCVPixelFormatType_32BGRA
                && !CVPixelBufferIsPlanar(image), "The source buffer changed extent or was not packed BGRA")
    var copy = Data(count: rowBytes * height)
    try require(CVPixelBufferLockBaseAddress(image, .readOnly) == kCVReturnSuccess,
                "Could not lock original BGRA pixels")
    defer { CVPixelBufferUnlockBaseAddress(image, .readOnly) }
    guard let source = CVPixelBufferGetBaseAddress(image) else {
        throw CaptureError(message: "Complete frame has no readable source pixels")
    }
    try copy.withUnsafeMutableBytes { (bytes: UnsafeMutableRawBufferPointer) in
        guard let target = bytes.baseAddress else {
            throw CaptureError(message: "Missing owned frame storage")
        }
        for y in 0..<height {
            target.advanced(by: y * rowBytes)
                .copyMemory(from: source.advanced(by: y * stride), byteCount: rowBytes)
        }
    }
    return copy
}

struct DisplayInclusion {
    static let width = 300
    static let height = 668
    // The configuration's backgroundColor property does not own this reference.
    private static let clear = CGColor(red: 0, green: 0, blue: 0, alpha: 0)

    let id: CGDirectDisplayID
    let bounds: CGRect
    let source: CGRect
    let reference: Data

    @MainActor
    static func mainDisplay(_ displays: [SCDisplay], source: CGRect) throws -> SCDisplay {
        let main = CGMainDisplayID()
        guard displays.count == 1, let display = displays.first, display.displayID == main else {
            throw CaptureError(message: "Expected a single main display for the stock window")
        }
        let bounds = CGDisplayBounds(main)
        try require(main != 0 && bounds == display.frame && bounds.origin == .zero
                    && bounds.width == CGFloat(CGDisplayPixelsWide(main))
                    && bounds.height == CGFloat(CGDisplayPixelsHigh(main))
                    && box(source).allSatisfy({ $0.isFinite && $0.rounded() == $0 })
                    && source.width == CGFloat(width) && source.height == CGFloat(height)
                    && bounds.contains(source), "The whole window is not an integral native 1x display source")
        return display
    }

    @MainActor
    static func admit(_ window: SCWindow, _ displays: [SCDisplay], _ windowFilter: SCContentFilter,
                      _ windowConfig: SCStreamConfiguration, _ output: URL) async throws
        -> (DisplayInclusion, SCContentFilter, SCStreamConfiguration) {
        let source = window.frame
        let display = try mainDisplay(displays, source: source)
        try require(windowFilter.contentRect == source && windowFilter.pointPixelScale == 1,
                    "The independent window does not expose the whole 1x source")
        let filter = SCContentFilter(display: display, including: [window])
        try require(windowFilter.style == .window && filter.style == .display,
                    "Native display admission requires distinct window and display filter styles")
        filter.includeMenuBar = false
        try require(filter.pointPixelScale == 1, "The display filter does not expose native 1x pixels")

        let config = CaptureSimulator.configuration(width: width, height: height)
        config.sourceRect = source // Display-local points, with the proved zero origin.
        config.shouldBeOpaque = false
        config.backgroundColor = clear
        config.includeChildWindows = false
        config.showMouseClicks = false

        CaptureSimulator.captureStage("display-admission-start")
        let independent = try await still(windowFilter, windowConfig)
        let included = try await still(filter, config)
        try require(independent == included, "Display source differs from the entire independent window BGRA")
        let corners = [3, width * 4 - 1, (height - 1) * width * 4 + 3, independent.count - 1]
        try require(corners.allSatisfy { independent[$0] == 0 },
                    "The independent window has no transparent exterior")
        let admission = DisplayInclusion(id: display.displayID, bounds: display.frame, source: source,
                                         reference: independent)
        let proof: [String: Any] = ["mode": "main-display-inclusion", "display_id": admission.id,
                                    "display_bounds_points": box(admission.bounds), "source_rect_points": box(source),
                                    "point_pixel_scale": 1, "independent_sha256": digest(independent),
                                    "included_sha256": digest(included)]
        try JSONSerialization.data(withJSONObject: proof, options: .sortedKeys)
            .write(to: output.appendingPathComponent("display-inclusion-admission.json"), options: .withoutOverwriting)
        CaptureSimulator.captureStage("display-admission-matched")
        return (admission, filter, config)
    }

    @MainActor
    private static func still(_ filter: SCContentFilter, _ config: SCStreamConfiguration) async throws -> Data {
        try await withCheckedThrowingContinuation { continuation in
            SCScreenshotManager.captureSampleBuffer(contentFilter: filter, configuration: config,
                                                    completionHandler: { @Sendable sample, error in
                if let error {
                    continuation.resume(throwing: error)
                    return
                }
                guard let sample, CMSampleBufferIsValid(sample), let image = CMSampleBufferGetImageBuffer(sample) else {
                    continuation.resume(throwing: CaptureError(message: "Display admission did not return an original BGRA sample"))
                    return
                }
                // Copy and unlock the Core Video buffer here. Only owned bytes cross back to the caller.
                continuation.resume(with: Result { try copyOriginalBGRA(image, width: Self.width, height: Self.height) })
            })
        }
    }

    func matchesWindowExterior(_ frame: Data) -> Bool {
        frame.withUnsafeBytes { (actual: UnsafeRawBufferPointer) in
            reference.withUnsafeBytes { (expected: UnsafeRawBufferPointer) in
                for offset in stride(from: 0, to: expected.count, by: 4) {
                    let alpha = expected[offset + 3]
                    if actual[offset + 3] != alpha { return false }
                    if alpha < 255 && (actual[offset] != expected[offset]
                                       || actual[offset + 1] != expected[offset + 1]
                                       || actual[offset + 2] != expected[offset + 2]) { return false }
                }
                return true
            }
        }
    }
}

final class OriginalFrames: NSObject, SCStreamOutput, SCStreamDelegate, @unchecked Sendable {
    private struct Sample {
        let row: [String: Any]
        let pixels: Data?
    }

    let queue = DispatchQueue(label: "simulator-window-original-frames")
    private let pixels: FileHandle
    private let rows: FileHandle
    private let expectedWidth: Int
    private let expectedHeight: Int
    private let displayAdmission: DisplayInclusion?
    private var index = 0
    private var admittedBytes = 0
    private var archivedFrames = 0
    private var archivedBytes = 0
    private var pending: [Sample] = []
    private var failure: String?

    init(output: URL, width: Int, height: Int, displayAdmission: DisplayInclusion?) throws {
        let pixelPath = output.appendingPathComponent("frames.bgra")
        let rowPath = output.appendingPathComponent("frames.jsonl")
        try Data().write(to: pixelPath, options: .withoutOverwriting)
        try Data().write(to: rowPath, options: .withoutOverwriting)
        self.pixels = try FileHandle(forWritingTo: pixelPath)
        self.rows = try FileHandle(forWritingTo: rowPath)
        self.expectedWidth = width
        self.expectedHeight = height
        self.displayAdmission = displayAdmission
        super.init()
    }

    private func invalidAttachment(_ field: String, _ value: Any?) -> CaptureError {
        let typeName = value.map { String(reflecting: type(of: $0)) } ?? "missing"
        return CaptureError(message: "Invalid original frame attachment \(field) (type: \(typeName))")
    }

    private func archivePending() throws {
        // Take the batch before writing. A partial archive must never be retried.
        let samples = pending
        pending.removeAll()
        for sample in samples {
            var row = sample.row
            if let frame = sample.pixels {
                // The first complete frame already passed full byte parity before bootstrap.
                if archivedFrames > 0, let displayAdmission = self.displayAdmission {
                    try require(displayAdmission.matchesWindowExterior(frame),
                                "Original display frame changed the admitted window exterior")
                }
                row["raw_offset"] = archivedBytes
                row["raw_length"] = frame.count
                row["raw_sha256"] = digest(frame)
                try pixels.write(contentsOf: frame)
                archivedBytes += frame.count
                archivedFrames += 1
            }
            var line = try JSONSerialization.data(withJSONObject: row, options: .sortedKeys)
            line.append(10)
            try rows.write(contentsOf: line)
        }
    }

    func stream(_ stream: SCStream, didOutputSampleBuffer sample: CMSampleBuffer, of type: SCStreamOutputType) {
        guard type == .screen, failure == nil else { return }
        do {
            try require(index < sampleLimit, "Callback budget exhausted")
            index += 1
            let arrival = mach_absolute_time()
            let pts = CMSampleBufferGetPresentationTimeStamp(sample)
            guard let array = CMSampleBufferGetSampleAttachmentsArray(sample, createIfNecessary: false)
                    as? [[SCStreamFrameInfo: Any]], let attachment = array.first else {
                throw CaptureError(message: "Missing original frame attachment dictionary")
            }
            guard let status = attachment[.status] as? Int, let frameStatus = SCFrameStatus(rawValue: status) else {
                throw invalidAttachment("status", attachment[.status])
            }
            var row: [String: Any] = [
                "index": index, "status": status, "complete": frameStatus == .complete, "host_ticks": String(arrival),
                "pts_value": String(pts.value), "pts_timescale": pts.timescale,
                "pts_flags": pts.flags.rawValue, "pts_epoch": String(pts.epoch),
            ]
            if let displayTime = attachment[.displayTime] as? NSNumber {
                row["display_ticks"] = displayTime.stringValue
            }
            var frame: Data?
            if frameStatus == .complete {
                try require(CMSampleBufferIsValid(sample), "Invalid complete sample buffer")
                try require(pts.isNumeric && pts.timescale > 0, "Invalid original sample PTS")
                guard let displayTickText = row["display_ticks"] as? String,
                      let ticks = UInt64(displayTickText), ticks > 0 else {
                    throw invalidAttachment("displayTime", attachment[.displayTime])
                }
                // ScreenCaptureKit attaches the Core Graphics dictionary representation.
                guard let rectangle = attachment[.contentRect] as? [String: Any],
                      let rect = CGRect(dictionaryRepresentation: rectangle as CFDictionary),
                      box(rect).allSatisfy(\.isFinite), rect.width > 0, rect.height > 0 else {
                    throw invalidAttachment("contentRect", attachment[.contentRect])
                }
                guard let scale = attachment[.scaleFactor] as? NSNumber,
                      scale.doubleValue.isFinite && scale.doubleValue > 0 else {
                    throw invalidAttachment("scaleFactor", attachment[.scaleFactor])
                }
                guard let contentScale = attachment[.contentScale] as? NSNumber,
                      contentScale.doubleValue.isFinite && contentScale.doubleValue > 0 else {
                    throw invalidAttachment("contentScale", attachment[.contentScale])
                }
                guard let image = CMSampleBufferGetImageBuffer(sample) else {
                    throw CaptureError(message: "Missing original complete sample image buffer")
                }
                let width = CVPixelBufferGetWidth(image)
                let height = CVPixelBufferGetHeight(image)
                let stride = CVPixelBufferGetBytesPerRow(image)
                let count = expectedWidth * expectedHeight * 4
                try require(count <= byteLimit - admittedBytes, "Original pixel archive reached its byte limit")
                let original = try copyOriginalBGRA(image, width: expectedWidth, height: expectedHeight)
                if let displayAdmission = self.displayAdmission {
                    let fullOutput = CGRect(origin: .zero, size: displayAdmission.source.size)
                    try require(rect == fullOutput && scale.doubleValue == 1 && contentScale.doubleValue == 1,
                                "Original display frame does not retain the full native output geometry")
                    if archivedFrames == 0 {
                        try require(original == displayAdmission.reference,
                                    "First display frame differs from the admitted BGRA stills")
                    }
                }
                frame = original
                admittedBytes += count
                row["geometry"] = ["content_rect": box(rect), "content_scale": contentScale.doubleValue,
                                   "scale_factor": scale.doubleValue, "width": width, "height": height,
                                   "source_stride": stride, "packed_stride": width * 4]
            }
            // Keep the end of the original callback's copy work, before deferred file writes.
            row["callback_finished_ticks"] = String(mach_absolute_time())
            pending.append(Sample(row: row, pixels: frame))
            // The host verifies this original ready frame before releasing the guest.
            if frame != nil && archivedFrames == 0 {
                try archivePending()
                CaptureSimulator.captureStage("ready-bootstrap-write-finished \(mach_absolute_time())")
            }
        } catch {
            failure = error.localizedDescription
        }
    }

    func stream(_ stream: SCStream, didStopWithError error: any Error) {
        queue.async { self.failure = self.failure ?? error.localizedDescription }
    }

    func completeCapture() -> [String: Any] {
        // stopCapture has returned and the stream output has been removed. Drain its serial callback queue.
        return queue.sync {
            do {
                try archivePending()
                try require(archivedFrames > 0 && archivedBytes == admittedBytes,
                            "Original frame archive was incomplete")
            } catch {
                failure = failure ?? error.localizedDescription
            }
            for handle in [pixels, rows] {
                do {
                    try handle.synchronize()
                } catch {
                    failure = failure ?? error.localizedDescription
                }
                do {
                    try handle.close()
                } catch {
                    failure = failure ?? error.localizedDescription
                }
            }
            return ["callbacks": index, "complete_frames": archivedFrames, "raw_bytes": archivedBytes,
                    "observer_error": failure.map { $0 as Any } ?? NSNull()]
        }
    }
}

@main
struct CaptureSimulator {
    @MainActor
    static func simulatorWindows() async throws {
        try require(CGPreflightScreenCaptureAccess(), "Screen Recording permission is not already available")
        let applications = NSRunningApplication.runningApplications(withBundleIdentifier: simulatorBundle)
        let inventory = try await SCShareableContent.excludingDesktopWindows(true, onScreenWindowsOnly: true)
        let windows = inventory.windows.compactMap { window -> [String: Any]? in
            guard let owner = window.owningApplication, owner.bundleIdentifier == simulatorBundle else {
                return nil
            }
            return ["id": window.windowID, "pid": owner.processID, "title": window.title ?? "",
                    "frame": box(window.frame)]
        }
        let all = applications.map { application -> [String: Any] in
            ["pid": application.processIdentifier, "bundle": application.bundleURL?.standardizedFileURL.path ?? ""]
        }
        let output = try JSONSerialization.data(withJSONObject: ["applications": all, "windows": windows],
                                                options: [.sortedKeys])
        FileHandle.standardOutput.write(output + Data([10]))
    }

    static func main() async {
        if CommandLine.arguments.dropFirst().elementsEqual(["--preflight-only"]) {
            if CGPreflightScreenCaptureAccess() {
                print("granted")
                exit(0)
            }
            print("denied")
            exit(3)
        }
        do {
            let args = Array(CommandLine.arguments.dropFirst())
            if args == ["--simulator-windows"] {
                try await simulatorWindows()
            } else if args.first == "--warm-stock-display-inclusion" {
                try await capture(Request(Array(args.dropFirst()), warmStock: true, displayInclusion: true))
            } else if args.first == "--warm-stock-calibration" {
                try await capture(Request(Array(args.dropFirst()), warmStock: true))
            } else if args.first == "--managed-calibration" {
                try await capture(Request(Array(args.dropFirst()), managed: true))
            } else {
                try await capture(Request(args))
            }
        }
        catch {
            FileHandle.standardError.write(Data((error.localizedDescription + "\n").utf8))
            exit(1)
        }
    }

    static func captureStage(_ stage: String) {
        FileHandle.standardError.write(Data(("capture-stage " + stage + "\n").utf8))
    }

    @MainActor
    static func configuration(width: Int, height: Int) -> SCStreamConfiguration {
        let config = SCStreamConfiguration()
        config.width = width
        config.height = height
        config.pixelFormat = kCVPixelFormatType_32BGRA
        config.minimumFrameInterval = .zero
        config.queueDepth = 5
        config.showsCursor = false
        config.capturesAudio = false
        return config
    }

    @MainActor
    static func capture(_ request: Request) async throws {
        try require(CGPreflightScreenCaptureAccess(), "Screen Recording permission is not already available")
        try require(!FileManager.default.fileExists(atPath: request.output.path), "Select a fresh archive path")
        try FileManager.default.createDirectory(at: request.output, withIntermediateDirectories: false,
                                                attributes: [.posixPermissions: 0o700])
        let home = try proveSimulator(request, stage: "before")
        captureStage("coregraphics-display")
        // Permission preflight and window enumeration can succeed before this CLI initializes CoreGraphics.
        try require(CGMainDisplayID() != 0, "No main display for the existing window session")
        captureStage("window-lookup")
        let (window, displays) = try await findWindow(request)
        captureStage("window-filter")
        let filter = SCContentFilter(desktopIndependentWindow: window)
        captureStage("window-scale")
        let scale = CGFloat(filter.pointPixelScale)
        captureStage("window-extent")
        let extent = filter.contentRect
        let scaledWidth = extent.width * scale
        let scaledHeight = extent.height * scale
        try require((1...4096).contains(scaledWidth) && (1...4096).contains(scaledHeight)
                    && scaledWidth == scaledWidth.rounded() && scaledHeight == scaledHeight.rounded(),
                    "The window's native pixel extent is not a bounded integer rectangle")
        let width = Int(scaledWidth)
        let height = Int(scaledHeight)
        let anchor = request.output.appendingPathComponent("guest-anchor.png")
        captureStage("guest-anchor")
        try simctl(["io", request.udid, "screenshot", anchor.path], "guest-anchor", request.output)
        let anchorBytes = try Data(contentsOf: anchor)
        try require(anchorBytes.starts(with: [137, 80, 78, 71, 13, 10, 26, 10]), "Missing original guest PNG")

        var timebase = mach_timebase_info_data_t()
        try require(mach_timebase_info(&timebase) == KERN_SUCCESS && timebase.numer > 0 && timebase.denom > 0,
                    "Cannot establish the host Mach clock scale")
        let config = configuration(width: width, height: height)
        let inclusion: (DisplayInclusion, SCContentFilter, SCStreamConfiguration)?
        if request.displayInclusion {
            inclusion = try await DisplayInclusion.admit(window, displays, filter, config, request.output)
        } else {
            inclusion = nil
        }
        let recorder = try OriginalFrames(output: request.output, width: width, height: height, displayAdmission: inclusion?.0)
        let stream = SCStream(filter: inclusion?.1 ?? filter, configuration: inclusion?.2 ?? config, delegate: recorder)
        try stream.addStreamOutput(recorder, type: .screen, sampleHandlerQueue: recorder.queue)
        var runError: String?
        var began = false
        let started = mach_absolute_time()
        do {
            captureStage("stream-start")
            try await stream.startCapture()
            began = true
            captureStage("stream-started")
            if !request.displayInclusion {
                FileHandle.standardOutput.write(Data("READY — start the already visible calibration now.\n".utf8))
            }
            try await Task.sleep(nanoseconds: request.managed ? 1_700_000_000 : 5_000_000_000)
            try await stream.stopCapture()
            began = false
        } catch {
            runError = error.localizedDescription
            if began { try? await stream.stopCapture() }
        }
        let stopped = mach_absolute_time()
        do { try stream.removeStreamOutput(recorder, type: .screen) }
        catch { runError = runError ?? error.localizedDescription }
        let summary = recorder.completeCapture()
        do {
            captureStage("final-window")
            let (final, finalDisplays) = try await findWindow(request)
            let finalFilter = SCContentFilter(desktopIndependentWindow: final)
            let finalHome = try proveSimulator(request, stage: "after")
            try require(final.frame == window.frame && finalFilter.contentRect == extent
                        && finalFilter.pointPixelScale == filter.pointPixelScale && finalHome == home,
                        "Simulator window geometry or guest ownership changed during capture")
            if let (admission, _, _) = inclusion {
                let display = try DisplayInclusion.mainDisplay(finalDisplays, source: final.frame)
                try require(display.displayID == admission.id && display.frame == admission.bounds,
                            "The admitted main display changed during capture")
            }
        } catch { runError = runError ?? error.localizedDescription }
        var manifest = summary
        manifest["schema"] = 1
        if request.managed {
            manifest["ownership"] = request.warmStock ? "warm-stock" : "managed-direct-local"
        }
        if request.displayInclusion {
            manifest["capture_mode"] = "main-display-inclusion"
        }
        manifest["run"] = request.run
        manifest["udid"] = request.udid
        manifest["runtime"] = request.runtime
        manifest["window_id"] = request.windowID
        manifest["owner_pid"] = request.pid
        manifest["owner_bundle"] = simulatorBundle
        manifest["title"] = request.title
        manifest["guest_home"] = home
        manifest["guest_anchor_sha256"] = digest(anchorBytes)
        manifest["window_frame_points"] = box(window.frame)
        manifest["filter_content_rect_points"] = box(extent)
        manifest["point_pixel_scale"] = Double(scale)
        manifest["width"] = width
        manifest["height"] = height
        manifest["mach_timebase_numer"] = timebase.numer
        manifest["mach_timebase_denom"] = timebase.denom
        manifest["capture_started_ticks"] = String(started)
        manifest["capture_stopped_ticks"] = String(stopped)
        manifest["limit_callbacks"] = sampleLimit
        manifest["limit_bytes"] = byteLimit
        manifest["capture_error"] = runError.map { $0 as Any } ?? NSNull()
        let finished = runError == nil && (summary["observer_error"] is NSNull)
        manifest["status"] = finished ? "finished" : "unverified"
        let json = try JSONSerialization.data(withJSONObject: manifest, options: [.prettyPrinted, .sortedKeys])
        try json.write(to: request.output.appendingPathComponent("capture.json"), options: .withoutOverwriting)
        try require(finished, "Capture incomplete; see capture.json")
    }
}
