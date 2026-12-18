package dev.roadsense.android.drive

import dev.roadsense.android.core.AlertEventDto
import dev.roadsense.android.core.RoadSenseEngineClient
import dev.roadsense.android.core.StepResultDto
import dev.roadsense.android.core.UpcomingSignDto
import dev.roadsense.wear.huawei.DeliveryOutcome
import dev.roadsense.wear.huawei.HuaweiWearEngineAdapter
import dev.roadsense.wear.huawei.WatchPayload

data class FreeDriveHudSnapshot(
    val speedKmh: Int,
    val speedLimitKmh: Int?,
    val inUrban: Boolean,
    val noOvertaking: Boolean,
    val gpsDegraded: Boolean,
    val alertLevel: Int,
    val primaryUpcoming: UpcomingSignDto?,
    val latestEvents: List<AlertEventDto>,
    val watchPayload: WatchPayload,
    val watchDelivery: DeliveryOutcome?
)

/**
 * Điều phối vòng lặp Lái tự do (Free-drive):
 * 1. Đẩy điểm GPS vào lõi Rust (`RoadSenseEngineClient`).
 * 2. Phát giọng nói cảnh báo tiếng Việt khi có sự kiện quan trọng.
 * 3. Đẩy `WatchPayload` gọn sang Huawei Watch qua `HuaweiWearEngineAdapter` (P2P / fallback NOTIFY).
 */
class FreeDriveController(
    private val engine: RoadSenseEngineClient,
    private val wearAdapter: HuaweiWearEngineAdapter? = null,
    private val speaker: VoiceAlertSpeaker = NoOpVoiceAlertSpeaker
) {
    private var lastOverspeedSpokenAtMs: Long = 0L

    fun changeVehicle(vehicleClass: String): Boolean = engine.setVehicle(vehicleClass)

    fun onLocationFix(
        timestampMs: Long,
        lat: Double,
        lon: Double,
        speedKmh: Double,
        headingDeg: Double,
        accuracyM: Double
    ): FreeDriveHudSnapshot {
        val step: StepResultDto = engine.processFix(
            timestampMs = timestampMs,
            lat = lat,
            lon = lon,
            speedKmh = speedKmh,
            headingDeg = headingDeg,
            accuracyM = accuracyM
        )

        for (ev in step.events) {
            val shouldSpeak = when (ev.eventType) {
                "overspeed_started" -> {
                    val elapsed = timestampMs - lastOverspeedSpokenAtMs
                    if (elapsed >= 6_000L || lastOverspeedSpokenAtMs == 0L) {
                        lastOverspeedSpokenAtMs = timestampMs
                        true
                    } else {
                        false
                    }
                }
                "sign_approaching", "speed_limit_changed", "entered_urban", "exited_urban" -> true
                else -> ev.level >= 2
            }
            if (shouldSpeak) {
                speaker.speak(ev.messageVi, urgent = ev.level >= 2)
            }
        }

        var watchOutcome: DeliveryOutcome? = null
        wearAdapter?.pushState(step.watchPayload, nowMs = timestampMs) { outcome ->
            watchOutcome = outcome
        }

        return FreeDriveHudSnapshot(
            speedKmh = step.watchPayload.spd,
            speedLimitKmh = step.state.speedLimitKmh,
            inUrban = step.state.inUrban,
            noOvertaking = step.state.noOvertaking,
            gpsDegraded = step.state.gpsDegraded,
            alertLevel = step.alertLevel,
            primaryUpcoming = step.upcoming.firstOrNull(),
            latestEvents = step.events,
            watchPayload = step.watchPayload,
            watchDelivery = watchOutcome
        )
    }
}
