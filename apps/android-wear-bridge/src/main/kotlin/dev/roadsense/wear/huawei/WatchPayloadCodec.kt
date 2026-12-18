package dev.roadsense.wear.huawei

/**
 * Cảnh báo biển báo/sự kiện gần nhất phía trước, khớp với `spec/watch-payload.schema.json`.
 */
data class WatchNextAlert(
    val k: String,
    val d: Int,
    val lim: Int? = null
)

/**
 * Gói tin trạng thái gửi từ điện thoại sang đồng hồ (giới hạn cứng < 1024 B, mục tiêu < 256 B).
 */
data class WatchPayload(
    val v: Int = 1,
    val spd: Int,
    val lim: Int? = null,
    val urb: Boolean? = null,
    val ovt: Boolean? = null,
    val nxt: WatchNextAlert? = null,
    val lvl: Int
)

data class FallbackNotification(
    val title: String,
    val text: String
)

/**
 * Bộ mã hóa `WatchPayload` thành JSON rút gọn cho Huawei Wear Engine P2P
 * và bản tin văn bản tiếng Việt <= 400 ký tự cho kênh dự phòng `NOTIFY`.
 */
object WatchPayloadCodec {
    const val PROTOCOL_VERSION = 1
    const val MAX_WEAR_ENGINE_BYTES = 1024
    const val TARGET_PAYLOAD_BYTES = 256
    const val MAX_NOTIFY_CHARS = 400
    const val WATCH_BUNDLE_NAME = "dev.roadsense.watch.lite"

    val ALLOWED_NEXT_KINDS = setOf(
        "spd",
        "cam",
        "avg",
        "urb_s",
        "urb_e",
        "ovt",
        "ovt_e",
        "toll",
        "rest",
        "turn",
        "wt"
    )

    private val NEXT_KIND_VI = mapOf(
        "spd" to "Biển tốc độ",
        "cam" to "Camera tốc độ",
        "avg" to "Đo tốc độ TB",
        "urb_s" to "Vào khu đông dân cư",
        "urb_e" to "Hết khu đông dân cư",
        "ovt" to "Cấm vượt",
        "ovt_e" to "Hết cấm vượt",
        "toll" to "Trạm thu phí",
        "rest" to "Trạm dừng nghỉ",
        "turn" to "Cấm rẽ/quay đầu",
        "wt" to "Hạn chế tải trọng"
    )

    fun validate(payload: WatchPayload) {
        require(payload.v == PROTOCOL_VERSION) {
            "Phiên bản gói tin v phải bằng $PROTOCOL_VERSION"
        }
        require(payload.spd in 0..250) {
            "Tốc độ spd phải nằm trong 0..250 km/h (nhận ${payload.spd})"
        }
        if (payload.lim != null) {
            require(payload.lim in 5..120) {
                "Giới hạn tốc độ lim phải nằm trong 5..120 km/h (nhận ${payload.lim})"
            }
        }
        require(payload.lvl in 0..3) {
            "Mức cảnh báo lvl phải nằm trong 0..3 (nhận ${payload.lvl})"
        }
        val nxt = payload.nxt
        if (nxt != null) {
            require(nxt.k in ALLOWED_NEXT_KINDS) {
                "Mã biển nxt.k không hợp lệ: ${nxt.k}"
            }
            require(nxt.d in 0..5000) {
                "Khoảng cách nxt.d phải nằm trong 0..5000 m (nhận ${nxt.d})"
            }
            if (nxt.lim != null) {
                require(nxt.lim in 5..120) {
                    "Giá trị nxt.lim phải nằm trong 5..120 km/h (nhận ${nxt.lim})"
                }
            }
        }
    }

    /**
     * Xuất JSON nén không khoảng trắng, kiểm tra chặt giới hạn < 1024 B của Wear Engine.
     */
    fun encodeMinifiedJson(payload: WatchPayload): ByteArray {
        validate(payload)
        val sb = StringBuilder(96)
        sb.append("{\"v\":").append(payload.v)
        sb.append(",\"spd\":").append(payload.spd)
        sb.append(",\"lim\":").append(payload.lim?.toString() ?: "null")
        if (payload.urb != null) {
            sb.append(",\"urb\":").append(payload.urb)
        }
        if (payload.ovt != null) {
            sb.append(",\"ovt\":").append(payload.ovt)
        }
        sb.append(",\"nxt\":")
        val nxt = payload.nxt
        if (nxt == null) {
            sb.append("null")
        } else {
            sb.append("{\"k\":\"").append(nxt.k).append('"')
            sb.append(",\"d\":").append(nxt.d)
            if (nxt.lim != null) {
                sb.append(",\"lim\":").append(nxt.lim)
            }
            sb.append('}')
        }
        sb.append(",\"lvl\":").append(payload.lvl)
        sb.append('}')

        val bytes = sb.toString().toByteArray(Charsets.UTF_8)
        require(bytes.size < MAX_WEAR_ENGINE_BYTES) {
            "Gói tin vượt ngưỡng 1 KB Wear Engine (${bytes.size} B)"
        }
        return bytes
    }

    fun isWithinTargetBudget(bytes: ByteArray): Boolean = bytes.size < TARGET_PAYLOAD_BYTES

    /**
     * Tạo thông báo mẫu tiếng Việt <= 400 ký tự cho kênh Wear Engine NOTIFY khi app Lite Wearable bị đóng.
     */
    fun formatFallbackNotification(payload: WatchPayload): FallbackNotification {
        validate(payload)
        val title = when (payload.lvl) {
            3 -> "VƯỢT TỐC ĐỘ"
            2 -> "Cảnh báo giao thông"
            else -> "RoadSense"
        }

        val parts = mutableListOf<String>()
        val limText = payload.lim?.toString() ?: "--"
        parts += "Tốc độ: ${payload.spd}/$limText km/h"

        val nxt = payload.nxt
        if (nxt != null) {
            val label = NEXT_KIND_VI[nxt.k] ?: nxt.k
            val suffix = if (nxt.lim != null) " ${nxt.lim} km/h" else ""
            parts += "Phía trước ${nxt.d} m: $label$suffix"
        }
        if (payload.urb == true) {
            parts += "Khu đông dân cư"
        }
        if (payload.ovt == true) {
            parts += "Đoạn cấm vượt"
        }

        var body = parts.joinToString(" | ")
        if (body.length > MAX_NOTIFY_CHARS) {
            body = body.take(MAX_NOTIFY_CHARS - 3) + "..."
        }
        return FallbackNotification(title = title, text = body)
    }
}
