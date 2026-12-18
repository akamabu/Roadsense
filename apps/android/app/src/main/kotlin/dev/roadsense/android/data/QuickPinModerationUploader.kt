package dev.roadsense.android.data

import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL

data class ModerationUploadSummary(
    val uploadedCount: Int,
    val createdIds: List<String>,
    val failedCount: Int,
    val lastError: String?
)

/**
 * Đẩy các điểm Ghim 1 chạm từ `QuickPinStore` lên máy chủ `tools/moderation-web` (`POST /api/reports`).
 * Tuân thủ Luật 91/2025/QH15: từ chối gửi nếu người dùng chưa xác nhận đã làm mờ khuôn mặt & biển số.
 */
object QuickPinModerationUploader {

    const val DEFAULT_MODERATION_URL = "http://10.0.2.2:8765"

    fun buildReportJson(
        pin: QuickPinDraft,
        facesAndPlatesBlurred: Boolean,
        reporterId: String = "android_quick_pin"
    ): JSONObject {
        require(facesAndPlatesBlurred) {
            "Bắt buộc xác nhận ảnh/chứng cứ không chứa khuôn mặt & biển số chưa làm mờ (Luật 91/2025/QH15)."
        }
        return JSONObject().apply {
            put("kind", pin.kind)
            put("lon", pin.lon)
            put("lat", pin.lat)
            put("bearing", pin.bearingDeg)
            put("evidence_url", "survey:android-${pin.id}")
            put("source", "user_report")
            put("reporter_id", reporterId)
            put("note", pin.note)
            if (pin.suggestedValue != null) {
                put("value", pin.suggestedValue)
                if (pin.kind == "speed_limit") {
                    put("unit", "km/h")
                }
            }
        }
    }

    fun uploadPins(
        serverBaseUrl: String,
        pins: List<QuickPinDraft>,
        facesAndPlatesBlurred: Boolean,
        reporterId: String = "android_quick_pin",
        timeoutMs: Int = 8_000
    ): ModerationUploadSummary {
        require(facesAndPlatesBlurred) {
            "Bắt buộc xác nhận đã làm mờ khuôn mặt & biển số trước khi gửi kiểm duyệt."
        }
        val endpoint = "${serverBaseUrl.trimEnd('/')}/api/reports"
        val created = mutableListOf<String>()
        var failed = 0
        var lastErr: String? = null

        for (pin in pins) {
            runCatching {
                val payload = buildReportJson(pin, facesAndPlatesBlurred = true, reporterId = reporterId)
                val body = payload.toString().toByteArray(Charsets.UTF_8)
                val conn = (URL(endpoint).openConnection() as HttpURLConnection).apply {
                    requestMethod = "POST"
                    doOutput = true
                    connectTimeout = timeoutMs
                    readTimeout = timeoutMs
                    setRequestProperty("Content-Type", "application/json; charset=utf-8")
                }
                try {
                    conn.outputStream.use { it.write(body) }
                    val code = conn.responseCode
                    val respText = (if (code in 200..299) conn.inputStream else conn.errorStream)
                        ?.use { it.readBytes().toString(Charsets.UTF_8) }
                        ?: ""
                    check(code in 200..299) { "HTTP $code: $respText" }
                    val respJson = JSONObject(respText)
                    created += respJson.optString("id", pin.id)
                } finally {
                    conn.disconnect()
                }
            }.onFailure { err ->
                failed++
                lastErr = err.message
            }
        }

        return ModerationUploadSummary(
            uploadedCount = created.size,
            createdIds = created,
            failedCount = failed,
            lastError = lastErr
        )
    }
}
