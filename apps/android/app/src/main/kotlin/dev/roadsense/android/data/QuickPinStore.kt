package dev.roadsense.android.data

import org.json.JSONObject
import java.io.File
import java.util.UUID

data class QuickPinDraft(
    val id: String,
    val timestampMs: Long,
    val lat: Double,
    val lon: Double,
    val bearingDeg: Int,
    val speedKmh: Int,
    val kind: String,
    val suggestedValue: Int?,
    val note: String
)

/**
 * Lưu nhanh điểm ghim 1 chạm khi đang lái để chủ động rà soát và gửi lên `tools/moderation-web`
 * khi xe đã dừng an toàn. Không gửi tự động dữ liệu cá nhân hay ảnh chưa làm mờ biển số.
 */
class QuickPinStore(private val storageFile: File) {

    fun appendPin(
        timestampMs: Long,
        lat: Double,
        lon: Double,
        bearingDeg: Int,
        speedKmh: Int,
        kind: String = "speed_camera",
        suggestedValue: Int? = null,
        note: String = "Ghim nhanh khi đang lái"
    ): QuickPinDraft {
        val normBearing = ((bearingDeg % 360) + 360) % 360
        val draft = QuickPinDraft(
            id = "pin-${UUID.randomUUID().toString().take(8)}",
            timestampMs = timestampMs,
            lat = lat,
            lon = lon,
            bearingDeg = normBearing,
            speedKmh = speedKmh.coerceIn(0, 250),
            kind = kind,
            suggestedValue = suggestedValue,
            note = note
        )
        storageFile.parentFile?.mkdirs()
        storageFile.appendText(toDraftJson(draft) + "\n", Charsets.UTF_8)
        return draft
    }

    fun listPins(): List<QuickPinDraft> {
        if (!storageFile.isFile) return emptyList()
        return storageFile.readLines(Charsets.UTF_8)
            .asSequence()
            .filter { it.isNotBlank() }
            .mapNotNull { line ->
                runCatching {
                    val obj = JSONObject(line)
                    QuickPinDraft(
                        id = obj.getString("id"),
                        timestampMs = obj.getLong("timestamp_ms"),
                        lat = obj.getDouble("lat"),
                        lon = obj.getDouble("lon"),
                        bearingDeg = obj.getInt("bearing_deg"),
                        speedKmh = obj.getInt("speed_kmh"),
                        kind = obj.getString("kind"),
                        suggestedValue = if (obj.has("suggested_value") && !obj.isNull("suggested_value")) {
                            obj.getInt("suggested_value")
                        } else {
                            null
                        },
                        note = obj.optString("note", "")
                    )
                }.getOrNull()
            }
            .toList()
    }

    fun clear() {
        if (storageFile.exists()) {
            storageFile.delete()
        }
    }

    companion object {
        fun toDraftJson(pin: QuickPinDraft): String =
            JSONObject()
                .put("id", pin.id)
                .put("timestamp_ms", pin.timestampMs)
                .put("lat", pin.lat)
                .put("lon", pin.lon)
                .put("bearing_deg", pin.bearingDeg)
                .put("speed_kmh", pin.speedKmh)
                .put("kind", pin.kind)
                .put("suggested_value", pin.suggestedValue ?: JSONObject.NULL)
                .put("note", pin.note)
                .toString()

        /**
         * Định dạng payload tương thích POST `/api/reports` của `tools/moderation-web`
         * kèm URL ảnh đối chứng đã làm mờ biển số/khuôn mặt.
         */
        fun toModerationReportJson(
            pin: QuickPinDraft,
            evidenceUrl: String,
            reporterId: String = "android_quick_pin"
        ): String {
            val obj = JSONObject()
                .put("kind", pin.kind)
                .put("lon", pin.lon)
                .put("lat", pin.lat)
                .put("bearing", pin.bearingDeg)
                .put("evidence_url", evidenceUrl)
                .put("source", "user_report")
                .put("reporter_id", reporterId)
                .put("note", pin.note)
            if (pin.suggestedValue != null) {
                obj.put("value", pin.suggestedValue)
            }
            return obj.toString()
        }
    }
}
