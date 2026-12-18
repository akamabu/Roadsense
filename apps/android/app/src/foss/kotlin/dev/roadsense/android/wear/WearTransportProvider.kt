package dev.roadsense.android.wear

import android.app.Activity
import android.content.Context
import dev.roadsense.wear.huawei.ConnectedWearDevice
import dev.roadsense.wear.huawei.WearEngineTransport

/**
 * Bản build FOSS thuần mã nguồn mở (không phụ thuộc HMS / Wear Engine AAR đóng nguồn).
 */
object WearTransportProvider {
    fun create(context: Context): WearEngineTransport {
        val _ctx = context.applicationContext
        return FossNoOpWearEngineTransport()
    }

    fun requestPermissionsIfSupported(activity: Activity, onDone: (Boolean) -> Unit) {
        val _act = activity
        onDone(false)
    }
}

private class FossNoOpWearEngineTransport : WearEngineTransport {
    override fun findConnectedDevice(): ConnectedWearDevice? = null

    override fun pingWatchApp(deviceId: String, watchBundleName: String, callback: (Boolean) -> Unit) =
        callback(false)

    override fun sendP2pBytes(
        deviceId: String,
        watchBundleName: String,
        watchCertFingerprintSha256: String,
        bytes: ByteArray,
        callback: (Boolean, String?) -> Unit
    ) = callback(false, "Bản FOSS không tích hợp HMS Wear Engine")

    override fun sendTemplateNotification(
        deviceId: String,
        watchBundleName: String,
        title: String,
        text: String,
        callback: (Boolean, String?) -> Unit
    ) = callback(false, "Bản FOSS không tích hợp HMS Wear Engine")
}
