package dev.roadsense.android.ui

import dev.roadsense.android.drive.FreeDriveHudSnapshot

data class FloatingBubbleUiState(
    val speedText: String,
    val limitText: String,
    val nextAlertText: String,
    val bgColorHex: String,
    val borderColorHex: String,
    val urgent: Boolean
)

/**
 * Chuẩn hóa dữ liệu hiển thị cho cửa sổ bong bóng nổi trên Google Maps / Grab.
 * Tách thuần logic khỏi Android `WindowManager` để unit test trực tiếp trên JVM.
 */
object FloatingBubbleFormatter {
    fun format(snap: FreeDriveHudSnapshot): FloatingBubbleUiState {
        val nxt = snap.primaryUpcoming
        val nextText = when {
            nxt != null -> "${nxt.distanceM} m · ${nxt.kind}"
            snap.coastDown != null -> "${snap.coastDown.targetKmh} km/h"
            snap.gpsDegraded -> "GPS yếu"
            else -> "An toàn"
        }
        val (bgHex, borderHex) = when {
            snap.alertLevel >= 3 -> "#8B0000" to "#FF5252"
            snap.alertLevel == 2 -> "#3B2500" to "#FFB300"
            else -> "#111827" to "#38BDF8"
        }
        return FloatingBubbleUiState(
            speedText = "${snap.speedKmh}",
            limitText = snap.speedLimitKmh?.toString() ?: "--",
            nextAlertText = nextText,
            bgColorHex = bgHex,
            borderColorHex = borderHex,
            urgent = snap.alertLevel >= 2
        )
    }
}
