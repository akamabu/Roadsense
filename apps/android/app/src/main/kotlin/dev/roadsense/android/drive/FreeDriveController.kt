package dev.roadsense.android.drive

import dev.roadsense.android.core.AlertEventDto
import dev.roadsense.android.core.AverageSpeedZoneDto
import dev.roadsense.android.core.CoastDownAdvisoryDto
import dev.roadsense.android.core.RoadSenseEngineClient
import dev.roadsense.android.core.StepResultDto
import dev.roadsense.android.core.TripScorecardDto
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
    val watchDelivery: DeliveryOutcome?,
    val safeDistanceM: Int? = null,
    val wetRoad: Boolean = false,
    val averageSpeedZone: AverageSpeedZoneDto? = null,
    val coastDown: CoastDownAdvisoryDto? = null,
    val hapticPattern: String = "none",
    val spokenSummaryVi: String? = null,
    val quietWatchOnlyMode: Boolean = false,
    val matchedWay: Long? = null,
    val roadLayer: Int = 0,
    val onElevatedWay: Boolean = false
)

/**
 * Điều phối vòng lặp Lái tự do (Free-drive):
 * 1. Đẩy điểm GPS vào lõi Rust (`RoadSenseEngineClient`).
 * 2. Gộp câu thông báo TTS tiếng Việt chống nói chồng (trừ khi bật Chế độ Gia đình đang ngủ).
 * 3. Đẩy `WatchPayload` gọn sang Huawei Watch qua `HuaweiWearEngineAdapter` (P2P / fallback NOTIFY).
 */
class FreeDriveController(
    private val engine: RoadSenseEngineClient,
    private val wearAdapter: HuaweiWearEngineAdapter? = null,
    private val speaker: VoiceAlertSpeaker = NoOpVoiceAlertSpeaker
) {
    private var lastOverspeedSpokenAtMs: Long = 0L

    @Volatile
    var quietWatchOnlyMode: Boolean = false

    fun changeVehicle(vehicleClass: String): Boolean = engine.setVehicle(vehicleClass)

    fun changeLane(lane: Int?): Boolean = engine.setLane(lane)

    fun setWetRoad(wetRoad: Boolean): Boolean = engine.setWetRoad(wetRoad)

    fun tripScorecard(): TripScorecardDto? = engine.tripScorecard()

    fun exportAnonymizedGpx(trimEndsM: Double = 300.0): String = engine.exportAnonymizedGpx(trimEndsM)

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

        if (!quietWatchOnlyMode && step.events.isNotEmpty()) {
            var anyEligible = false
            var urgent = false
            for (ev in step.events) {
                val eligible = when (ev.eventType) {
                    "overspeed_started", "avg_zone_overspeed" -> {
                        val elapsed = timestampMs - lastOverspeedSpokenAtMs
                        if (elapsed >= 6_000L || lastOverspeedSpokenAtMs == 0L) {
                            lastOverspeedSpokenAtMs = timestampMs
                            true
                        } else {
                            false
                        }
                    }
                    "sign_approaching", "speed_limit_changed", "entered_urban", "exited_urban",
                    "avg_zone_entered", "avg_zone_exited" -> true
                    else -> ev.level >= 2
                }
                if (eligible) {
                    anyEligible = true
                    if (ev.level >= 2) urgent = true
                }
            }
            if (anyEligible) {
                val line = step.spokenSummaryVi?.takeIf { it.isNotBlank() }
                    ?: step.events.first().messageVi
                speaker.speak(line, urgent = urgent)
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
            watchDelivery = watchOutcome,
            safeDistanceM = step.state.safeDistanceM,
            wetRoad = step.state.wetRoad,
            averageSpeedZone = step.state.averageSpeedZone,
            coastDown = step.coastDown,
            hapticPattern = step.hapticPattern,
            spokenSummaryVi = step.spokenSummaryVi,
            quietWatchOnlyMode = quietWatchOnlyMode,
            matchedWay = step.state.matchedWay,
            roadLayer = step.state.roadLayer,
            onElevatedWay = step.state.onElevatedWay
        )
    }
}
