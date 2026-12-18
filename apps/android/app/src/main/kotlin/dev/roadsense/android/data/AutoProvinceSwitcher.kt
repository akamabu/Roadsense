package dev.roadsense.android.data

import java.io.File

data class InstalledProvinceBBox(
    val iso: String,
    val name: String,
    val packDir: File,
    val minLon: Double,
    val minLat: Double,
    val maxLon: Double,
    val maxLat: Double
)

data class ProvinceSwitchDecision(
    val targetIso: String,
    val targetName: String,
    val targetPackDir: File
)

/**
 * Tự động phát hiện khi xe đi qua ranh giới giữa hai tỉnh đã cài gói dữ liệu.
 * Áp dụng ngưỡng trễ `hysteresisDeg` (~330 m nằm trong buffer biên giới 500 m)
 * để không bị chuyển đổi qua lại liên tục khi chạy sát ranh giới.
 */
class AutoProvinceSwitcher(
    initialActiveIso: String?,
    private val packs: List<InstalledProvinceBBox>,
    private val hysteresisDeg: Double = 0.003
) {
    var activeIso: String? = initialActiveIso
        private set

    fun evaluate(lat: Double, lon: Double): ProvinceSwitchDecision? {
        if (packs.isEmpty()) return null

        val current = packs.firstOrNull { it.iso == activeIso }
        if (current != null && containsWithMargin(current, lat, lon, margin = hysteresisDeg)) {
            return null
        }

        val strictTarget = packs.firstOrNull { p ->
            p.iso != activeIso && containsWithMargin(p, lat, lon, margin = -hysteresisDeg)
        } ?: if (current == null || !containsWithMargin(current, lat, lon, margin = hysteresisDeg)) {
            packs.firstOrNull { p -> p.iso != activeIso && containsWithMargin(p, lat, lon, margin = 0.0) }
        } else {
            null
        }

        return strictTarget?.let {
            activeIso = it.iso
            ProvinceSwitchDecision(
                targetIso = it.iso,
                targetName = it.name,
                targetPackDir = it.packDir
            )
        }
    }

    private fun containsWithMargin(p: InstalledProvinceBBox, lat: Double, lon: Double, margin: Double): Boolean {
        return lon >= (p.minLon - margin) &&
            lon <= (p.maxLon + margin) &&
            lat >= (p.minLat - margin) &&
            lat <= (p.maxLat + margin)
    }
}
