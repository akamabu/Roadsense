import Foundation

#if canImport(WatchConnectivity)
import WatchConnectivity

/// Cầu nối WatchConnectivity gửi `WatchPayload` JSON (< 256 B) từ iPhone sang Apple Watch:
/// - `sendMessageData` tức thì khi Apple Watch đang mở & reachable.
/// - `updateApplicationContext` đồng bộ trạng thái gần nhất khi app đồng hồ chạy nền hoặc vào Smart Stack.
public final class WatchConnectivityBridge: NSObject, WCSessionDelegate {
    public var onReceivePayload: ((WatchPayload) -> Void)?

    public override init() {
        super.init()
    }

    public func activate() {
        guard WCSession.isSupported() else { return }
        WCSession.default.delegate = self
        WCSession.default.activate()
    }

    public func push(payload: WatchPayload) {
        guard WCSession.isSupported(), WCSession.default.activationState == .activated else {
            return
        }
        guard let data = try? payload.encodeMinified() else {
            return
        }
        let session = WCSession.default
        if session.isReachable {
            session.sendMessageData(data, replyHandler: nil, errorHandler: nil)
        } else {
            try? session.updateApplicationContext(["payload": data])
        }
    }

    public func session(
        _ session: WCSession,
        activationDidCompleteWith activationState: WCSessionActivationState,
        error: Error?
    ) {}

    #if os(iOS)
    public func sessionDidBecomeInactive(_ session: WCSession) {}
    public func sessionDidDeactivate(_ session: WCSession) {
        session.activate()
    }
    #endif

    public func session(_ session: WCSession, didReceiveMessageData messageData: Data) {
        if let decoded = try? WatchPayload.decode(from: messageData) {
            onReceivePayload?(decoded)
        }
    }

    public func session(_ session: WCSession, didReceiveApplicationContext applicationContext: [String: Any]) {
        if let data = applicationContext["payload"] as? Data,
           let decoded = try? WatchPayload.decode(from: data) {
            onReceivePayload?(decoded)
        }
    }
}
#endif
