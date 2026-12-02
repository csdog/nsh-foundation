import Foundation
import XCTest

final class NSHHomeInterruptionTests: XCTestCase {
    private struct PilotFailure: Error, CustomStringConvertible {
        let description: String

        init(_ description: String) {
            self.description = description
        }
    }

    private struct Observation: Encodable {
        let event: String
        let state: String
        let observerUptimeSeconds: TimeInterval
        let observerPID: Int32
    }

    private func coordinatorURL() throws -> URL {
        let environment = ProcessInfo.processInfo.environment
        guard let token = environment["NSH_HOME_PILOT_RUN_ID"],
              token.range(of: "^[0-9a-f]{32}$", options: .regularExpression) != nil,
              let portText = environment["NSH_HOME_PILOT_PORT"],
              let port = UInt16(portText), port > 0,
              let session = URL(string: "http://127.0.0.1:\(port)/v1/pilot/\(token)") else {
            throw PilotFailure("Configure a fresh loopback coordinator port and run ID in the UI test runner.")
        }
        return session
    }

    private func request(_ path: [String], at session: URL, using transport: URLSession,
                         method: String = "GET", body: Data? = nil) async throws -> (Int, Data) {
        let url = path.reduce(session) { $0.appendingPathComponent($1) }
        var request = URLRequest(url: url, cachePolicy: .reloadIgnoringLocalCacheData, timeoutInterval: 1)
        request.httpMethod = method
        request.httpBody = body
        if body != nil {
            request.setValue("application/json", forHTTPHeaderField: "Content-Type")
        }
        let (data, response) = try await transport.data(for: request)
        guard let http = response as? HTTPURLResponse, http.url == url else {
            throw PilotFailure("Coordinator returned an invalid or redirected response.")
        }
        return (http.statusCode, data)
    }

    @MainActor
    func testLoopbackReachability() async throws {
        guard ProcessInfo.processInfo.environment["NSH_HOME_PILOT_REACHABILITY"] == "1" else {
            throw XCTSkip("Run only as the explicit Home sidecar reachability preflight.")
        }
        let session = try coordinatorURL()
        let transport = URLSession(configuration: .ephemeral)
        defer { transport.invalidateAndCancel() }
        do {
            let (status, body) = try await request(["reachability"], at: session, using: transport)
            guard status == 200, body == Data("NSH_HOME_LOOPBACK_OK".utf8) else {
                throw PilotFailure("Expected the loopback challenge response, got HTTP \(status).")
            }
            print("NSH_HOME_LOOPBACK_REACHABLE")
        } catch {
            func describe(_ error: NSError, depth: Int = 0) -> String {
                var detail = "\(error.domain) \(error.code): \(error.localizedDescription)"
                if let path = error.userInfo["_NSURLErrorNWPathKey"] {
                    detail += " [network path: \(path)]"
                }
                if depth < 3, let underlying = error.userInfo[NSUnderlyingErrorKey] as? NSError {
                    detail += " [underlying: \(describe(underlying, depth: depth + 1))]"
                }
                return detail.replacingOccurrences(of: session.lastPathComponent, with: "<run-id>")
            }
            let detail = (error as? PilotFailure)?.description ?? describe(error as NSError)
            XCTFail("NSH_HOME_LOOPBACK_ERROR \(detail)")
        }
    }

    @MainActor
    func testHomeInterruption() async throws {
        if ProcessInfo.processInfo.environment["NSH_HOME_PILOT_REACHABILITY"] == "1" {
            throw XCTSkip("A connectivity preflight never drives the NSH application.")
        }
        continueAfterFailure = false
        let session = try coordinatorURL()

        let app = XCUIApplication(bundleIdentifier: "com.longbridge.nsh.host")
        let clock = ProcessInfo.processInfo
        let observerPID = clock.processIdentifier
        let transport = URLSession(configuration: .ephemeral)
        defer { transport.invalidateAndCancel() }

        func isBackground(_ state: XCUIApplication.State) -> Bool {
            state == .runningBackground || state == .runningBackgroundSuspended
        }

        func stateName(_ state: XCUIApplication.State) -> String {
            switch state {
            case .notRunning: return "notRunning"
            case .runningBackgroundSuspended: return "runningBackgroundSuspended"
            case .runningBackground: return "runningBackground"
            case .runningForeground: return "runningForeground"
            case .unknown: return "unknown"
            @unknown default: return "unexpected"
            }
        }

        func record(_ event: String, _ state: XCUIApplication.State) async throws {
            let observation = Observation(event: event, state: stateName(state),
                                          observerUptimeSeconds: clock.systemUptime, observerPID: observerPID)
            let body = try JSONEncoder().encode(observation)
            let (status, _) = try await request(["events"], at: session, using: transport, method: "POST", body: body)
            guard status == 204 else { throw PilotFailure("Coordinator refused event \(event): HTTP \(status).") }
        }

        func permitted(_ action: String) async throws -> Bool {
            let (status, bytes) = try await request(["permit", action], at: session, using: transport)
            if status == 204 { return false }
            guard status == 200, bytes == Data(action.utf8) else {
                throw PilotFailure("Coordinator returned an invalid \(action) permit.")
            }
            return true
        }

        func waitForForeground(seconds: TimeInterval) async throws {
            let deadline = clock.systemUptime + seconds
            while clock.systemUptime < deadline {
                if app.state == .runningForeground { return }
                try await Task.sleep(nanoseconds: 50_000_000)
            }
            throw PilotFailure("The NSH host did not reach the foreground.")
        }

        try await waitForForeground(seconds: 30)
        try await record("armed", .runningForeground)
        let interruptDeadline = clock.systemUptime + 30
        var goHome = false
        while clock.systemUptime < interruptDeadline {
            guard app.state == .runningForeground else {
                throw PilotFailure("The NSH host left the foreground before the Home request.")
            }
            if try await permitted("interrupt") {
                goHome = true
                break
            }
            try await Task.sleep(nanoseconds: 50_000_000)
        }
        guard goHome, app.state == .runningForeground else {
            throw PilotFailure("No valid Home permit while the NSH host was in front.")
        }
        try await record("home-request", .runningForeground)
        guard app.state == .runningForeground else {
            throw PilotFailure("The NSH host lost the foreground before Home was pressed.")
        }
        XCUIDevice.shared.press(.home)
        try await record("home-returned", app.state)

        let backgroundDeadline = clock.systemUptime + 5
        while true {
            let state = app.state
            if isBackground(state) {
                break
            }
            guard state == .runningForeground, clock.systemUptime < backgroundDeadline else {
                throw PilotFailure("Home did not leave the existing NSH host running in the background.")
            }
            try await Task.sleep(nanoseconds: 50_000_000)
        }
        let firstBackground = clock.systemUptime
        let resumeDeadline = firstBackground + 15
        while clock.systemUptime < resumeDeadline {
            let state = app.state
            guard isBackground(state) else {
                throw PilotFailure("The NSH host left the background before the sidecar activated it.")
            }
            try await record("background-observed", state)
            if clock.systemUptime - firstBackground >= 0.40, try await permitted("resume") {
                let beforeActivate = app.state
                guard isBackground(beforeActivate) else {
                    throw PilotFailure("The host was no longer in the background at the activation boundary.")
                }
                try await record("activate-request", beforeActivate)
                guard isBackground(app.state) else {
                    throw PilotFailure("The host changed state immediately before activation.")
                }
                app.activate()
                try await record("activate-returned", app.state)
                try await waitForForeground(seconds: 5)
                try await record("foreground-observed", .runningForeground)
                return
            }
            try await Task.sleep(nanoseconds: 50_000_000)
        }
        throw PilotFailure("No resume permit for the existing backgrounded NSH host.")
    }
}
