package dev.roadsense.android.ui

import android.content.res.Configuration
import dev.roadsense.android.drive.FreeDriveHudSnapshot

data class CarHudState(
    val isCarMode: Boolean,
    val title: String,
    val subtitle: String,
    val speedText: String,
    val limitText: String,
    val urgent: Boolean
)

/**
 * Nhận diện màn hình giải trí ô tô (`UI_MODE_TYPE_CAR`) để tự chuyển sang bố cục tương phản lớn
 * ít thao tác và tóm tắt thông báo tương thích màn hình xe.
 */
object CarHudPresenter {
    fun isCarUiMode(uiMode: Int): Boolean =
        (uiMode and Configuration.UI_MODE_TYPE_MASK) == Configuration.UI_MODE_TYPE_CAR

    fun format(snap: FreeDriveHudSnapshot, carModeActive: Boolean): CarHudState {
        val nxt = snap.primaryUpcoming
        val limStr = snap.speedLimitKmh?.toString() ?: "--"
        val title = when {
            snap.alertLevel >= 3 -> "VƯỢT TỐC ĐỘ (${snap.speedKmh}/$limStr km/h)"
            nxt != null -> "Phía trước ${nxt.distanceM} m: ${nxt.kind}"
            else -> "RoadSense • Giới hạn $limStr km/h"
        }
        val subtitle = buildList {
            snap.safeDistanceM?.let { add("Điều 11: ≥ ${it}m") }
            if (snap.wetRoad) add("Đường trơn")
            if (snap.onElevatedWay) add("Cầu vượt")
            snap.coastDown?.let { add(it.hintVi) }
        }.joinToString(" • ").ifBlank { "© OpenStreetMap contributors" }

        return CarHudState(
            isCarMode = carModeActive,
            title = title,
            subtitle = subtitle,
            speedText = "${snap.speedKmh}",
            limitText = limStr,
            urgent = snap.alertLevel >= 2
        )
    }
}
