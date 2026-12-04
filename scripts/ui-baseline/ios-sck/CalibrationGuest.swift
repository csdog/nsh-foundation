import CoreGraphics
import CryptoKit
import Darwin
import Dispatch
import QuartzCore
import UIKit

struct CallbackReceipt: Codable {
    let frame: Int
    let callback_ms: Double
    let observed_ms: Double
}

struct GuestReceipt: Codable {
    let run: String
    let frameCount: Int
    let callbacks: [CallbackReceipt]
}

struct DrawStamp: Codable {
    let ordinal: Int
    let mach_ticks: UInt64
}

struct DrawReceipt: Codable {
    let run: String
    let request_sha256: String
    let callback_sha256: String
    let pid: Int32
    let bundle: String
    let directory_device: Int32
    let directory_inode: UInt64
    let draws: [DrawStamp]
    let mach_timebase_numer: UInt32
    let mach_timebase_denom: UInt32
    let kernel_boot_uuid: String?
    let kernel_boot_errno: Int32?
}

final class CalibrationView: UIView {
    private let nonce: String
    private let nonceBytes: [UInt8]
    private let folder: URL
    private var frameNumber = 0
    private var ready = false
    private var released = false
    private var callbacks: [CallbackReceipt] = []
    private var displayLink: CADisplayLink?
    private let observeDraws: Bool
    private var drawStamps: [DrawStamp] = []
    private var drawWindow: ObjectIdentifier?
    private var drawWindowInvalid = false
    private var callbackOriginal: Data?
    private var drawRequestWatch: DispatchSourceFileSystemObject?

    init(nonce: String, folder: URL, observeDraws: Bool) {
        self.nonce = nonce
        self.observeDraws = observeDraws
        self.nonceBytes = stride(from: 0, to: nonce.count, by: 2).map { offset in
            let start = nonce.index(nonce.startIndex, offsetBy: offset)
            let end = nonce.index(start, offsetBy: 2)
            return UInt8(nonce[start..<end], radix: 16)!
        }
        self.folder = folder
        super.init(frame: .zero)
        if observeDraws {
            drawStamps.reserveCapacity(33)
            watchDrawRequest()
        }
        backgroundColor = UIColor(white: 0.25, alpha: 1)
        isOpaque = true
    }

    required init?(coder: NSCoder) { nil }

    deinit {
        drawRequestWatch?.cancel()
    }

    private func watchDrawRequest() {
        let directory = folder.appendingPathComponent("draw-observation", isDirectory: true)
        let fd = open(directory.path, O_RDONLY | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC)
        guard fd >= 0 else { return }
        let watch = DispatchSource.makeFileSystemObjectSource(fileDescriptor: fd, eventMask: .write, queue: .main)
        watch.setEventHandler { [weak self] in
            MainActor.assumeIsolated { self?.writeDrawReceipt(directoryFD: fd) }
        }
        watch.setCancelHandler { _ = close(fd) }
        drawRequestWatch = watch
        watch.resume()
    }

    private func writeDrawReceipt(directoryFD: Int32) {
        let requestFD = openat(directoryFD, "request", O_RDONLY | O_NOFOLLOW | O_NONBLOCK | O_CLOEXEC)
        guard requestFD >= 0 else { return }
        // The watch owns the directory descriptor until synchronous publication returns.
        defer {
            drawRequestWatch?.cancel()
            drawRequestWatch = nil
        }
        let source = FileHandle(fileDescriptor: requestFD, closeOnDealloc: true)
        var properties = stat()
        var directory = stat()
        guard let callbackOriginal, let window, !drawWindowInvalid, drawWindow == ObjectIdentifier(window),
              let bundle = Bundle.main.bundleIdentifier,
              fstat(directoryFD, &directory) == 0, directory.st_mode & mode_t(S_IFMT) == mode_t(S_IFDIR),
              fstat(requestFD, &properties) == 0, properties.st_mode & mode_t(S_IFMT) == mode_t(S_IFREG),
              properties.st_size == 42 else { return }
        do {
            guard let request = try source.read(upToCount: 43), request.count == 42,
                  let text = String(data: request, encoding: .ascii),
                  text.range(of: "^" + nonce + "\\n[0-9a-f]{32}\\n$", options: .regularExpression) != nil
            else { return }
            var timebase = mach_timebase_info_data_t()
            _ = mach_timebase_info(&timebase)
            var boot = [CChar](repeating: 0, count: 37)
            var length = boot.count
            let result = boot.withUnsafeMutableBufferPointer {
                sysctlbyname("kern.bootsessionuuid", $0.baseAddress, &length, nil, 0)
            }
            let bootError: Int32? = result == 0 ? nil : errno
            let bootUUID: String? = result == 0 && length == 37 && boot.last == 0 ? String(cString: boot) : nil
            let digest = { (bytes: Data) in SHA256.hash(data: bytes).map { String(format: "%02x", $0) }.joined() }
            let reply = DrawReceipt(run: nonce, request_sha256: digest(request), callback_sha256: digest(callbackOriginal),
                                    pid: getpid(), bundle: bundle, directory_device: directory.st_dev,
                                    directory_inode: directory.st_ino, draws: drawStamps,
                                    mach_timebase_numer: timebase.numer, mach_timebase_denom: timebase.denom,
                                    kernel_boot_uuid: bootUUID, kernel_boot_errno: bootError)
            let replyFD = openat(directoryFD, "reply.pending",
                                 O_WRONLY | O_CREAT | O_EXCL | O_NOFOLLOW | O_CLOEXEC, mode_t(0o600))
            guard replyFD >= 0 else { return }
            defer { _ = unlinkat(directoryFD, "reply.pending", 0) }
            let output = FileHandle(fileDescriptor: replyFD, closeOnDealloc: true)
            try output.write(contentsOf: JSONEncoder().encode(reply))
            try output.close()
            guard linkat(directoryFD, "reply.pending", directoryFD, "reply", 0) == 0 else { return }
        } catch {
            NSLog("Calibration draw receipt unavailable: %@", error.localizedDescription)
        }
    }

    override func didMoveToWindow() {
        super.didMoveToWindow()
        if let drawWindow, window.map({ ObjectIdentifier($0) }) != drawWindow {
            // An absent or replaced window permanently invalidates this optional receipt.
            drawWindowInvalid = true
        }
        guard window != nil else {
            displayLink?.invalidate()
            displayLink = nil
            return
        }
        guard displayLink == nil, frameNumber < 32 else { return }
        let link = CADisplayLink(target: self, selector: #selector(tick(_:)))
        link.add(to: .main, forMode: .common)
        displayLink = link
    }

    override func draw(_ rect: CGRect) {
        guard let context = UIGraphicsGetCurrentContext(), bounds.width > 64 else { return }
        let width = floor(min(320, bounds.width - 32) / 16) * 16
        let cellWidth = width / 16
        let cellHeight = cellWidth
        let origin = CGPoint(x: floor((bounds.width - width) / 2), y: floor(safeAreaInsets.top + 70))
        let witness = CGRect(x: origin.x, y: origin.y, width: width, height: 6 * cellHeight)
        context.setAllowsAntialiasing(false)
        context.setFillColor(UIColor.magenta.cgColor)
        context.fill(witness.insetBy(dx: -6, dy: -6))
        let bytes = [UInt8(0x9d)] + nonceBytes + [UInt8(frameNumber)]
        for (row, byte) in bytes.enumerated() {
            for column in 0..<16 {
                let bit = byte & (UInt8(0x80) >> (column % 8)) != 0
                context.setFillColor((bit == (column < 8) ? UIColor.white : UIColor.black).cgColor)
                context.fill(CGRect(x: origin.x + CGFloat(column) * cellWidth,
                                    y: origin.y + CGFloat(row) * cellHeight,
                                    width: cellWidth, height: cellHeight))
            }
        }
        // Record the first real draw of each existing counter, with no file writes here.
        if observeDraws, !drawWindowInvalid, let window {
            let current = ObjectIdentifier(window)
            if drawWindow == nil {
                drawWindow = current
            }
            if drawWindow != current {
                drawWindowInvalid = true
            } else if drawStamps.count < 33, drawStamps.last?.ordinal != frameNumber {
                drawStamps.append(DrawStamp(ordinal: frameNumber, mach_ticks: mach_absolute_time()))
            }
        }
        if !ready, frameNumber == 0, window != nil {
            do {
                try Data(nonce.utf8).write(to: folder.appendingPathComponent("ready"), options: .atomic)
                ready = true
            } catch {
                NSLog("Failed to publish initial calibration readiness: %@", error.localizedDescription)
            }
        }
    }

    @objc private func tick(_ link: CADisplayLink) {
        guard ready, frameNumber < 32 else { return }
        if !released {
            guard (try? String(contentsOf: folder.appendingPathComponent("release"), encoding: .utf8)) == nonce
            else { return }
            released = true
        }
        frameNumber += 1
        callbacks.append(CallbackReceipt(frame: frameNumber, callback_ms: link.timestamp * 1000,
                                         observed_ms: CACurrentMediaTime() * 1000))
        setNeedsDisplay()
        if frameNumber == 32 {
            link.invalidate()
            displayLink = nil
            do {
                let receipt = GuestReceipt(run: nonce, frameCount: frameNumber, callbacks: callbacks)
                let original = try JSONEncoder().encode(receipt)
                try original.write(to: folder.appendingPathComponent("guest-callbacks.json"), options: .atomic)
                if observeDraws {
                    callbackOriginal = original
                }
            } catch {
                NSLog("Failed to publish calibration callbacks: %@", error.localizedDescription)
            }
        }
    }
}

@main
final class CalibrationGuest: UIResponder, UIApplicationDelegate {
    var window: UIWindow?

    func application(_ application: UIApplication,
                     didFinishLaunchingWithOptions launchOptions: [UIApplication.LaunchOptionsKey: Any]?) -> Bool {
        let args = ProcessInfo.processInfo.arguments
        guard let marker = args.firstIndex(of: "--calibration-nonce"), marker + 1 < args.count else { return false }
        let nonce = args[marker + 1]
        guard nonce.range(of: "^[a-f0-9]{8}$", options: .regularExpression) != nil else { return false }
        let folder = FileManager.default.urls(for: .documentDirectory, in: .userDomainMask)[0]
        let root = UIViewController()
        root.view = CalibrationView(nonce: nonce, folder: folder, observeDraws: args.contains("--observe-calibration-draws"))
        let owned = UIWindow(frame: UIScreen.main.bounds)
        owned.rootViewController = root
        owned.makeKeyAndVisible()
        window = owned
        return true
    }
}
