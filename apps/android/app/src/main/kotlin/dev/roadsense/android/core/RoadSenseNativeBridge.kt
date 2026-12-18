package dev.roadsense.android.core

import dev.roadsense.wear.huawei.WatchNextAlert
import dev.roadsense.wear.huawei.WatchPayload
import org.json.JSONArray
import org.json.JSONObject
import java.io.Closeable

data class AverageSpeedZoneDto(
    val sectionId: String,
    val limitKmh: Int,
    val totalLengthM: Int,
    val traveledM: Int,
    val remainingM: Int,
    val elapsedS: Int,
    val currentAvgKmh: Int,
    val recommendedKmh: Int,
    val isOverLimit: Boolean
)

data class CoastDownAdvisoryDto(
    val targetKmh: Int,
    val distanceM: Int,
    val requiredDistanceM: Int,
    val progressPct: Int,
    val urgency: String,
    val isSpeedCliff: Boolean,
    val hintVi: String
)

data class RoadStateDto(
    val matchedWay: Long?,
    val travelForward: Boolean,
    val speedLimitKmh: Int?,
    val minSpeedKmh: Int?,
    val inUrban: Boolean,
    val noOvertaking: Boolean,
    val gpsDegraded: Boolean,
    val safeDistanceM: Int? = null,
    val wetRoad: Boolean = false,
    val currentLane: Int? = null,
    val roadLayer: Int = 0,
    val onElevatedWay: Boolean = false,
    val averageSpeedZone: AverageSpeedZoneDto? = null
)

data class TripScorecardDto(
    val totalDistanceM: Int,
    val durationS: Int,
    val fixCount: Int,
    val maxSpeedKmh: Int,
    val avgSpeedKmh: Int,
    val overspeedEvents: Int,
    val overspeedDurationS: Int,
    val smoothCoastDowns: Int,
    val hardBrakeAdvisories: Int,
    val avgSpeedZonesPassed: Int,
    val avgSpeedZonesCompliant: Int,
    val safetyScore: Int,
    val grade: String,
    val summaryVi: String
)

data class UpcomingSignDto(
    val id: String,
    val kind: String,
    val qcvnCode: String?,
    val distanceM: Int,
    val value: Double?
)

data class AlertEventDto(
    val timestampMs: Long,
    val eventType: String,
    val signId: String?,
    val kind: String?,
    val level: Int,
    val distanceM: Int?,
    val limitKmh: Int?,
    val messageVi: String
)

data class StepResultDto(
    val state: RoadStateDto,
    val upcoming: List<UpcomingSignDto>,
    val alertLevel: Int,
    val events: List<AlertEventDto>,
    val watchPayload: WatchPayload,
    val watchPayloadMinified: String,
    val watchPayloadBytes: Int,
    val coastDown: CoastDownAdvisoryDto? = null,
    val hapticPattern: String = "none",
    val spokenSummaryVi: String? = null
)

interface RoadSenseEngineClient : Closeable {
    fun setVehicle(vehicleClass: String): Boolean
    fun setLane(lane: Int?): Boolean = true
    fun setWetRoad(wetRoad: Boolean): Boolean = true
    fun processFix(
        timestampMs: Long,
        lat: Double,
        lon: Double,
        speedKmh: Double,
        headingDeg: Double,
        accuracyM: Double
    ): StepResultDto
    fun tripScorecard(): TripScorecardDto? = null
    fun exportAnonymizedGpx(trimEndsM: Double = 300.0): String = ""
}

object RoadSenseNativeBridge {
    @Volatile
    private var loaded = false

    @Synchronized
    fun ensureLoaded(explicitPath: String? = null) {
        if (loaded) return
        val path = explicitPath ?: System.getProperty("roadsense.ffi.lib")
        if (!path.isNullOrBlank()) {
            System.load(path)
        } else {
            System.loadLibrary("roadsense_ffi")
        }
        loaded = true
    }

    @JvmStatic
    external fun nativeVersion(): String

    @JvmStatic
    external fun nativeCreateFromFiles(
        roadsPath: String,
        signsPath: String,
        vehicleClass: String,
        initialUrban: Boolean
    ): Long

    @JvmStatic
    external fun nativeCreateFromJson(
        roadsJson: String,
        signsJson: String,
        vehicleClass: String,
        initialUrban: Boolean
    ): Long

    @JvmStatic
    external fun nativeSetVehicle(handlePtr: Long, vehicleClass: String): Boolean

    @JvmStatic
    external fun nativeSetLane(handlePtr: Long, lane: Int): Boolean

    @JvmStatic
    external fun nativeSetWetRoad(handlePtr: Long, wetRoad: Boolean): Boolean

    @JvmStatic
    external fun nativeProcessFixJson(
        handlePtr: Long,
        timestampMs: Long,
        lat: Double,
        lon: Double,
        speedKmh: Double,
        headingDeg: Double,
        accuracyM: Double
    ): String

    @JvmStatic
    external fun nativeDefaultSpeedLimitKmh(
        vehicleClass: String,
        roadType: String,
        inUrban: Boolean
    ): Int

    @JvmStatic
    external fun nativeSafeDistanceM(
        speedKmh: Int,
        wetRoad: Boolean
    ): Int

    @JvmStatic
    external fun nativeTripScorecardJson(handlePtr: Long): String

    @JvmStatic
    external fun nativeExportAnonymizedGpx(handlePtr: Long, trimEndsM: Double): String

    @JvmStatic
    external fun nativeDestroy(handlePtr: Long)

    fun openFromFiles(
        roadsPath: String,
        signsPath: String,
        vehicleClass: String = "car_light",
        initialUrban: Boolean = false
    ): NativeRoadSenseEngine {
        ensureLoaded()
        val ptr = nativeCreateFromFiles(roadsPath, signsPath, vehicleClass, initialUrban)
        check(ptr != 0L) { "Không khởi tạo được native RoadSenseEngine từ tệp" }
        return NativeRoadSenseEngine(ptr)
    }

    fun openFromJson(
        roadsJson: String,
        signsJson: String,
        vehicleClass: String = "car_light",
        initialUrban: Boolean = false
    ): NativeRoadSenseEngine {
        ensureLoaded()
        val ptr = nativeCreateFromJson(roadsJson, signsJson, vehicleClass, initialUrban)
        check(ptr != 0L) { "Không khởi tạo được native RoadSenseEngine từ JSON" }
        return NativeRoadSenseEngine(ptr)
    }
}

class NativeRoadSenseEngine internal constructor(
    @Volatile private var handlePtr: Long
) : RoadSenseEngineClient {

    @Synchronized
    override fun setVehicle(vehicleClass: String): Boolean {
        check(handlePtr != 0L) { "Engine đã được giải phóng" }
        return RoadSenseNativeBridge.nativeSetVehicle(handlePtr, vehicleClass)
    }

    @Synchronized
    override fun setLane(lane: Int?): Boolean {
        check(handlePtr != 0L) { "Engine đã được giải phóng" }
        return RoadSenseNativeBridge.nativeSetLane(handlePtr, lane ?: 0)
    }

    @Synchronized
    override fun setWetRoad(wetRoad: Boolean): Boolean {
        check(handlePtr != 0L) { "Engine đã được giải phóng" }
        return RoadSenseNativeBridge.nativeSetWetRoad(handlePtr, wetRoad)
    }

    @Synchronized
    override fun processFix(
        timestampMs: Long,
        lat: Double,
        lon: Double,
        speedKmh: Double,
        headingDeg: Double,
        accuracyM: Double
    ): StepResultDto {
        check(handlePtr != 0L) { "Engine đã được giải phóng" }
        val json = RoadSenseNativeBridge.nativeProcessFixJson(
            handlePtr,
            timestampMs,
            lat,
            lon,
            speedKmh,
            headingDeg,
            accuracyM
        )
        return parseStepResultJson(json)
    }

    @Synchronized
    override fun tripScorecard(): TripScorecardDto {
        check(handlePtr != 0L) { "Engine đã được giải phóng" }
        val raw = RoadSenseNativeBridge.nativeTripScorecardJson(handlePtr)
        return parseTripScorecardJson(raw)
    }

    @Synchronized
    override fun exportAnonymizedGpx(trimEndsM: Double): String {
        check(handlePtr != 0L) { "Engine đã được giải phóng" }
        return RoadSenseNativeBridge.nativeExportAnonymizedGpx(handlePtr, trimEndsM)
    }

    @Synchronized
    override fun close() {
        val ptr = handlePtr
        if (ptr != 0L) {
            handlePtr = 0L
            RoadSenseNativeBridge.nativeDestroy(ptr)
        }
    }

    companion object {
        private fun optNullableInt(obj: JSONObject, key: String): Int? =
            if (!obj.has(key) || obj.isNull(key)) null else obj.getInt(key)

        private fun optNullableLong(obj: JSONObject, key: String): Long? =
            if (!obj.has(key) || obj.isNull(key)) null else obj.getLong(key)

        private fun optNullableDouble(obj: JSONObject, key: String): Double? =
            if (!obj.has(key) || obj.isNull(key)) null else obj.getDouble(key)

        private fun optNullableBool(obj: JSONObject, key: String): Boolean? =
            if (!obj.has(key) || obj.isNull(key)) null else obj.getBoolean(key)

        private fun optNullableString(obj: JSONObject, key: String): String? =
            if (!obj.has(key) || obj.isNull(key)) null else obj.getString(key)

        private fun parseAlertLevel(raw: Any?): Int = when (raw) {
            is Number -> raw.toInt()
            is String -> when (raw.lowercase()) {
                "normal" -> 0
                "info" -> 1
                "warning" -> 2
                "overspeed" -> 3
                else -> 0
            }
            else -> 0
        }

        fun parseTripScorecardJson(rawJson: String): TripScorecardDto {
            val o = JSONObject(rawJson)
            return TripScorecardDto(
                totalDistanceM = o.getInt("total_distance_m"),
                durationS = o.getInt("duration_s"),
                fixCount = o.getInt("fix_count"),
                maxSpeedKmh = o.getInt("max_speed_kmh"),
                avgSpeedKmh = o.getInt("avg_speed_kmh"),
                overspeedEvents = o.getInt("overspeed_events"),
                overspeedDurationS = o.getInt("overspeed_duration_s"),
                smoothCoastDowns = o.getInt("smooth_coast_downs"),
                hardBrakeAdvisories = o.getInt("hard_brake_advisories"),
                avgSpeedZonesPassed = o.getInt("avg_speed_zones_passed"),
                avgSpeedZonesCompliant = o.getInt("avg_speed_zones_compliant"),
                safetyScore = o.getInt("safety_score"),
                grade = o.getString("grade"),
                summaryVi = o.getString("summary_vi")
            )
        }

        fun parseStepResultJson(rawJson: String): StepResultDto {
            val root = JSONObject(rawJson)
            val sObj = root.getJSONObject("state")
            val avgObj = if (sObj.has("average_speed_zone") && !sObj.isNull("average_speed_zone")) {
                sObj.getJSONObject("average_speed_zone")
            } else {
                null
            }
            val avgZone = avgObj?.let {
                AverageSpeedZoneDto(
                    sectionId = it.getString("section_id"),
                    limitKmh = it.getInt("limit_kmh"),
                    totalLengthM = it.getInt("total_length_m"),
                    traveledM = it.getInt("traveled_m"),
                    remainingM = it.getInt("remaining_m"),
                    elapsedS = it.getInt("elapsed_s"),
                    currentAvgKmh = it.getInt("current_avg_kmh"),
                    recommendedKmh = it.getInt("recommended_kmh"),
                    isOverLimit = it.optBoolean("is_over_limit", false)
                )
            }

            val state = RoadStateDto(
                matchedWay = optNullableLong(sObj, "matched_way"),
                travelForward = sObj.optBoolean("travel_forward", true),
                speedLimitKmh = optNullableInt(sObj, "speed_limit_kmh"),
                minSpeedKmh = optNullableInt(sObj, "min_speed_kmh"),
                inUrban = sObj.optBoolean("in_urban", false),
                noOvertaking = sObj.optBoolean("no_overtaking", false),
                gpsDegraded = sObj.optBoolean("gps_degraded", false),
                safeDistanceM = optNullableInt(sObj, "safe_distance_m"),
                wetRoad = sObj.optBoolean("wet_road", false),
                currentLane = optNullableInt(sObj, "current_lane"),
                roadLayer = sObj.optInt("road_layer", 0),
                onElevatedWay = sObj.optBoolean("on_elevated_way", false),
                averageSpeedZone = avgZone
            )

            val upArr = root.optJSONArray("upcoming") ?: JSONArray()
            val upcoming = buildList(upArr.length()) {
                for (i in 0 until upArr.length()) {
                    val u = upArr.getJSONObject(i)
                    add(
                        UpcomingSignDto(
                            id = u.getString("id"),
                            kind = u.getString("kind"),
                            qcvnCode = optNullableString(u, "qcvn_code"),
                            distanceM = u.getInt("distance_m"),
                            value = optNullableDouble(u, "value")
                        )
                    )
                }
            }

            val aObj = root.getJSONObject("alert")
            val alertLevel = parseAlertLevel(aObj.opt("level"))

            val evArr = aObj.optJSONArray("events") ?: JSONArray()
            val events = buildList(evArr.length()) {
                for (i in 0 until evArr.length()) {
                    val e = evArr.getJSONObject(i)
                    add(
                        AlertEventDto(
                            timestampMs = e.getLong("timestamp_ms"),
                            eventType = e.getString("event_type"),
                            signId = optNullableString(e, "sign_id"),
                            kind = optNullableString(e, "kind"),
                            level = parseAlertLevel(e.opt("level")),
                            distanceM = optNullableInt(e, "distance_m"),
                            limitKmh = optNullableInt(e, "limit_kmh"),
                            messageVi = e.getString("message_vi")
                        )
                    )
                }
            }

            val cdObj = if (aObj.has("coast_down") && !aObj.isNull("coast_down")) {
                aObj.getJSONObject("coast_down")
            } else {
                null
            }
            val coastDown = cdObj?.let {
                CoastDownAdvisoryDto(
                    targetKmh = it.getInt("target_kmh"),
                    distanceM = it.getInt("distance_m"),
                    requiredDistanceM = it.getInt("required_distance_m"),
                    progressPct = it.getInt("progress_pct"),
                    urgency = it.getString("urgency"),
                    isSpeedCliff = it.optBoolean("is_speed_cliff", false),
                    hintVi = it.getString("hint_vi")
                )
            }

            val wObj = aObj.getJSONObject("watch_payload")
            val nxtObj = if (wObj.has("nxt") && !wObj.isNull("nxt")) wObj.getJSONObject("nxt") else null
            val watchNext = nxtObj?.let {
                WatchNextAlert(
                    k = it.getString("k"),
                    d = it.getInt("d"),
                    lim = optNullableInt(it, "lim")
                )
            }
            val watchPayload = WatchPayload(
                v = wObj.getInt("v"),
                spd = wObj.getInt("spd"),
                lim = optNullableInt(wObj, "lim"),
                urb = optNullableBool(wObj, "urb"),
                ovt = optNullableBool(wObj, "ovt"),
                nxt = watchNext,
                lvl = wObj.getInt("lvl")
            )

            return StepResultDto(
                state = state,
                upcoming = upcoming,
                alertLevel = alertLevel,
                events = events,
                watchPayload = watchPayload,
                watchPayloadMinified = root.getString("watch_payload_minified"),
                watchPayloadBytes = root.getInt("watch_payload_bytes"),
                coastDown = coastDown,
                hapticPattern = aObj.optString("haptic_pattern", "none"),
                spokenSummaryVi = optNullableString(aObj, "spoken_summary_vi")
            )
        }
    }
}
