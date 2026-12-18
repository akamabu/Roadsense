package dev.roadsense.wear.huawei

data class ConnectedWearDevice(
    val id: String,
    val name: String,
    val isConnected: Boolean
)

enum class DeliveryChannel {
    P2P,
    NOTIFY_FALLBACK,
    SKIPPED
}

data class DeliveryOutcome(
    val channel: DeliveryChannel,
    val payloadBytes: Int,
    val withinTargetBudget: Boolean,
    val success: Boolean,
    val reason: String? = null
)

/**
 * Lớp trừu tượng bọc SDK Huawei Wear Engine (`DeviceClient`, `P2pClient`, `NotifyClient`, `AuthClient`)
 * để tách biệt logic điều phối khỏi mã phụ thuộc AAR khi kiểm thử độc lập.
 */
interface WearEngineTransport {
    fun findConnectedDevice(): ConnectedWearDevice?

    fun pingWatchApp(
        deviceId: String,
        watchBundleName: String,
        callback: (appReachable: Boolean) -> Unit
    )

    fun sendP2pBytes(
        deviceId: String,
        watchBundleName: String,
        watchCertFingerprintSha256: String,
        bytes: ByteArray,
        callback: (ok: Boolean, error: String?) -> Unit
    )

    fun sendTemplateNotification(
        deviceId: String,
        watchBundleName: String,
        title: String,
        text: String,
        callback: (ok: Boolean, error: String?) -> Unit
    )
}

data class BridgePolicy(
    val watchBundleName: String = WatchPayloadCodec.WATCH_BUNDLE_NAME,
    val watchCertFingerprintSha256: String,
    val pingCacheMs: Long = 4_000L,
    val fallbackNotifyCooldownMs: Long = 8_000L
)

/**
 * Bộ điều phối gửi trạng thái dẫn đường từ app Android sang Huawei Watch:
 * 1. Mã hóa gói tin JSON rút gọn (< 1024 B, kiểm tra ngân sách < 256 B).
 * 2. Ưu tiên gửi qua `P2pClient` nếu app đồng hồ (`dev.roadsense.watch.lite`) đang mở và phản hồi `ping`.
 * 3. Tự động chuyển sang kênh dự phòng `NotifyClient` (tối đa 400 ký tự) khi app đồng hồ bị hủy
 *    (hành vi mặc định của Lite Wearable khi người dùng thoát về mặt đồng hồ) và có cảnh báo `lvl >= 2`.
 */
class HuaweiWearEngineAdapter(
    private val transport: WearEngineTransport,
    private val policy: BridgePolicy
) {
    private var lastPingAtMs: Long = 0L
    private var lastWatchAppOpen: Boolean = false
    private var lastNotifyAtMs: Long = 0L
    private var lastNotifyLevel: Int = 0

    fun pushState(
        payload: WatchPayload,
        nowMs: Long,
        onResult: (DeliveryOutcome) -> Unit
    ) {
        val bytes = WatchPayloadCodec.encodeMinifiedJson(payload)
        val withinTarget = WatchPayloadCodec.isWithinTargetBudget(bytes)

        val device = transport.findConnectedDevice()
        if (device == null || !device.isConnected) {
            onResult(
                DeliveryOutcome(
                    channel = DeliveryChannel.SKIPPED,
                    payloadBytes = bytes.size,
                    withinTargetBudget = withinTarget,
                    success = false,
                    reason = "Chưa có đồng hồ Huawei kết nối qua Huawei Health"
                )
            )
            return
        }

        val pingIsFresh = (nowMs - lastPingAtMs) in 0 until policy.pingCacheMs
        if (pingIsFresh && lastWatchAppOpen) {
            sendViaP2p(device.id, payload, bytes, withinTarget, nowMs, onResult)
            return
        }

        transport.pingWatchApp(device.id, policy.watchBundleName) { reachable ->
            lastPingAtMs = nowMs
            lastWatchAppOpen = reachable
            if (reachable) {
                sendViaP2p(device.id, payload, bytes, withinTarget, nowMs, onResult)
            } else {
                sendViaFallbackIfNeeded(
                    deviceId = device.id,
                    payload = payload,
                    payloadBytes = bytes.size,
                    withinTarget = withinTarget,
                    nowMs = nowMs,
                    fallbackReason = null,
                    onResult = onResult
                )
            }
        }
    }

    private fun sendViaP2p(
        deviceId: String,
        payload: WatchPayload,
        bytes: ByteArray,
        withinTarget: Boolean,
        nowMs: Long,
        onResult: (DeliveryOutcome) -> Unit
    ) {
        transport.sendP2pBytes(
            deviceId = deviceId,
            watchBundleName = policy.watchBundleName,
            watchCertFingerprintSha256 = policy.watchCertFingerprintSha256,
            bytes = bytes
        ) { ok, err ->
            if (ok) {
                onResult(
                    DeliveryOutcome(
                        channel = DeliveryChannel.P2P,
                        payloadBytes = bytes.size,
                        withinTargetBudget = withinTarget,
                        success = true
                    )
                )
            } else {
                lastWatchAppOpen = false
                sendViaFallbackIfNeeded(
                    deviceId = deviceId,
                    payload = payload,
                    payloadBytes = bytes.size,
                    withinTarget = withinTarget,
                    nowMs = nowMs,
                    fallbackReason = err,
                    onResult = onResult
                )
            }
        }
    }

    private fun sendViaFallbackIfNeeded(
        deviceId: String,
        payload: WatchPayload,
        payloadBytes: Int,
        withinTarget: Boolean,
        nowMs: Long,
        fallbackReason: String? = null,
        onResult: (DeliveryOutcome) -> Unit
    ) {
        if (payload.lvl < 2) {
            onResult(
                DeliveryOutcome(
                    channel = DeliveryChannel.SKIPPED,
                    payloadBytes = payloadBytes,
                    withinTargetBudget = withinTarget,
                    success = true,
                    reason = "App đồng hồ đóng và lvl=${payload.lvl} (< 2), không làm phiền bằng NOTIFY"
                )
            )
            return
        }

        val escalated = payload.lvl > lastNotifyLevel
        val cooldownElapsed = (nowMs - lastNotifyAtMs) >= policy.fallbackNotifyCooldownMs
        if (!escalated && !cooldownElapsed) {
            onResult(
                DeliveryOutcome(
                    channel = DeliveryChannel.SKIPPED,
                    payloadBytes = payloadBytes,
                    withinTargetBudget = withinTarget,
                    success = true,
                    reason = "Đang trong thời gian nghỉ kênh NOTIFY"
                )
            )
            return
        }

        val note = WatchPayloadCodec.formatFallbackNotification(payload)
        transport.sendTemplateNotification(
            deviceId = deviceId,
            watchBundleName = policy.watchBundleName,
            title = note.title,
            text = note.text
        ) { ok, err ->
            if (ok) {
                lastNotifyAtMs = nowMs
                lastNotifyLevel = payload.lvl
            }
            onResult(
                DeliveryOutcome(
                    channel = DeliveryChannel.NOTIFY_FALLBACK,
                    payloadBytes = payloadBytes,
                    withinTargetBudget = withinTarget,
                    success = ok,
                    reason = err ?: fallbackReason
                )
            )
        }
    }
}
