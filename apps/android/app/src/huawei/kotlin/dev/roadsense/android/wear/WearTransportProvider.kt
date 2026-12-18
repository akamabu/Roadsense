package dev.roadsense.android.wear

import android.app.Activity
import android.content.Context
import com.huawei.wearengine.HiWear
import com.huawei.wearengine.auth.AuthCallback
import com.huawei.wearengine.auth.Permission
import com.huawei.wearengine.common.WearEngineErrorCode
import com.huawei.wearengine.device.Device
import com.huawei.wearengine.notify.Action
import com.huawei.wearengine.notify.Notification
import com.huawei.wearengine.notify.NotificationTemplate
import com.huawei.wearengine.p2p.Message
import com.huawei.wearengine.p2p.PingCallback
import com.huawei.wearengine.p2p.SendCallback
import dev.roadsense.wear.huawei.ConnectedWearDevice
import dev.roadsense.wear.huawei.WearEngineTransport
import java.util.concurrent.ConcurrentHashMap

object WearTransportProvider {
    fun create(context: Context): WearEngineTransport = HuaweiHmsWearEngineTransport(context.applicationContext)

    fun requestPermissionsIfSupported(activity: Activity, onDone: (Boolean) -> Unit) {
        val authClient = HiWear.getAuthClient(activity)
        authClient.requestPermission(
            object : AuthCallback {
                override fun onOk(permissions: Array<out Permission>?) {
                    val granted = permissions?.isNotEmpty() == true
                    onDone(granted)
                }

                override fun onCancel() {
                    onDone(false)
                }
            },
            Permission.DEVICE_MANAGER,
            Permission.NOTIFY
        ).addOnFailureListener {
            onDone(false)
        }
    }
}

/**
 * Triển khai thật `WearEngineTransport` sử dụng `com.huawei.hms:wearengine:5.0.3.304`.
 * Giao tiếp bất đồng bộ với Huawei Health để lấy danh sách đồng hồ ghép đôi, ping app đồng hồ,
 * gửi gói tin P2P < 1 KB và gửi thông báo mẫu NOTIFY <= 400 ký tự khi app đồng hồ bị đóng.
 */
class HuaweiHmsWearEngineTransport(context: Context) : WearEngineTransport {
    private val appContext = context.applicationContext
    private val deviceClient = HiWear.getDeviceClient(appContext)
    private val p2pClient = HiWear.getP2pClient(appContext)
    private val notifyClient = HiWear.getNotifyClient(appContext)

    private val cachedDevices = ConcurrentHashMap<String, Device>()
    @Volatile
    private var lastDeviceRefreshMs: Long = 0L

    override fun findConnectedDevice(): ConnectedWearDevice? {
        refreshDevicesAsyncIfNeeded()
        val connected = cachedDevices.values.firstOrNull { it.isConnected } ?: return null
        return ConnectedWearDevice(
            id = connected.uuid,
            name = connected.name,
            isConnected = connected.isConnected
        )
    }

    private fun refreshDevicesAsyncIfNeeded() {
        val now = System.currentTimeMillis()
        if (now - lastDeviceRefreshMs < 4_000L && cachedDevices.isNotEmpty()) {
            return
        }
        lastDeviceRefreshMs = now
        deviceClient.bondedDevices.addOnSuccessListener { devices ->
            cachedDevices.clear()
            for (d in devices.orEmpty()) {
                val id = d.uuid ?: continue
                cachedDevices[id] = d
            }
        }
    }

    override fun pingWatchApp(
        deviceId: String,
        watchBundleName: String,
        callback: (appReachable: Boolean) -> Unit
    ) {
        val device = cachedDevices[deviceId]
        if (device == null) {
            callback(false)
            return
        }
        p2pClient.setPeerPkgName(watchBundleName)
        p2pClient.ping(device, PingCallback { errCode ->
            val running = errCode == WearEngineErrorCode.ERROR_CODE_P2P_WATCH_APP_RUNNING ||
                errCode == WearEngineErrorCode.ERROR_CODE_SUCCESS
            callback(running)
        }).addOnFailureListener {
            callback(false)
        }
    }

    override fun sendP2pBytes(
        deviceId: String,
        watchBundleName: String,
        watchCertFingerprintSha256: String,
        bytes: ByteArray,
        callback: (ok: Boolean, error: String?) -> Unit
    ) {
        val device = cachedDevices[deviceId]
        if (device == null) {
            callback(false, "Thiết bị Huawei chưa kết nối")
            return
        }
        p2pClient
            .setPeerPkgName(watchBundleName)
            .setPeerFingerPrint(watchCertFingerprintSha256)

        val message = Message.Builder()
            .setPayload(bytes)
            .setDescription("roadsense-watch-payload")
            .build()

        p2pClient.send(
            device,
            message,
            object : SendCallback {
                override fun onSendResult(resultCode: Int) {
                    if (resultCode == WearEngineErrorCode.ERROR_CODE_COMM_SUCCESS ||
                        resultCode == WearEngineErrorCode.ERROR_CODE_SUCCESS
                    ) {
                        callback(true, null)
                    } else {
                        callback(false, WearEngineErrorCode.getErrorMsgFromCode(resultCode))
                    }
                }

                override fun onSendProgress(progress: Long) = Unit
            }
        ).addOnFailureListener { err ->
            callback(false, err.message ?: "Lỗi gửi P2P Wear Engine")
        }
    }

    override fun sendTemplateNotification(
        deviceId: String,
        watchBundleName: String,
        title: String,
        text: String,
        callback: (ok: Boolean, error: String?) -> Unit
    ) {
        val device = cachedDevices[deviceId]
        if (device == null) {
            callback(false, "Thiết bị Huawei chưa kết nối")
            return
        }
        val responded = java.util.concurrent.atomic.AtomicBoolean(false)
        val notification = Notification.Builder()
            .setTemplateId(NotificationTemplate.NOTIFICATION_TEMPLATE_NO_BUTTON)
            .setPackageName(watchBundleName)
            .setTitle(title)
            .setText(text)
            .setAction(object : Action {
                override fun onResult(n: Notification?, feedback: Int) {
                    if (responded.compareAndSet(false, true)) {
                        callback(true, null)
                    }
                }

                override fun onError(n: Notification?, errCode: Int, errMsg: String?) {
                    if (responded.compareAndSet(false, true)) {
                        callback(false, errMsg ?: WearEngineErrorCode.getErrorMsgFromCode(errCode))
                    }
                }
            })
            .build()

        notifyClient.notify(device, notification)
            .addOnSuccessListener {
                if (responded.compareAndSet(false, true)) {
                    callback(true, null)
                }
            }
            .addOnFailureListener { err ->
                if (responded.compareAndSet(false, true)) {
                    callback(false, err.message ?: "Lỗi gửi thông báo NOTIFY Wear Engine")
                }
            }
    }
}
