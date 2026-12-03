import CoreGraphics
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

final class CalibrationView: UIView {
    private let nonce: String
    private let nonceBytes: [UInt8]
    private let folder: URL
    private var frameNumber = 0
    private var ready = false
    private var released = false
    private var callbacks: [CallbackReceipt] = []
    private var displayLink: CADisplayLink?

    init(nonce: String, folder: URL) {
        self.nonce = nonce
        self.nonceBytes = stride(from: 0, to: nonce.count, by: 2).map { offset in
            let start = nonce.index(nonce.startIndex, offsetBy: offset)
            let end = nonce.index(start, offsetBy: 2)
            return UInt8(nonce[start..<end], radix: 16)!
        }
        self.folder = folder
        super.init(frame: .zero)
        backgroundColor = UIColor(white: 0.25, alpha: 1)
        isOpaque = true
    }

    required init?(coder: NSCoder) { nil }

    override func didMoveToWindow() {
        super.didMoveToWindow()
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
                try JSONEncoder().encode(receipt)
                    .write(to: folder.appendingPathComponent("guest-callbacks.json"), options: .atomic)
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
        root.view = CalibrationView(nonce: nonce, folder: folder)
        let owned = UIWindow(frame: UIScreen.main.bounds)
        owned.rootViewController = root
        owned.makeKeyAndVisible()
        window = owned
        return true
    }
}
