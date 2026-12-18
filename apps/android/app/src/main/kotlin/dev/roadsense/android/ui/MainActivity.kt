package dev.roadsense.android.ui

import android.Manifest
import android.content.Intent
import android.content.pm.PackageManager
import android.graphics.Color
import android.os.Build
import android.os.Bundle
import android.view.View
import android.widget.AdapterView
import android.widget.ArrayAdapter
import android.widget.Button
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.Spinner
import android.widget.TextView
import androidx.activity.result.contract.ActivityResultContracts
import androidx.appcompat.app.AppCompatActivity
import androidx.core.content.ContextCompat
import dev.roadsense.android.R
import dev.roadsense.android.core.RoadSenseNativeBridge
import dev.roadsense.android.data.ProvincePackManager
import dev.roadsense.android.data.QuickPinStore
import dev.roadsense.android.drive.AndroidTtsVoiceAlertSpeaker
import dev.roadsense.android.drive.FreeDriveController
import dev.roadsense.android.drive.FreeDriveHudSnapshot
import dev.roadsense.android.drive.GpxTrackParser
import dev.roadsense.android.drive.VoiceAlertSpeaker
import dev.roadsense.android.service.FreeDriveForegroundService
import dev.roadsense.android.service.LiveLocationBus
import dev.roadsense.android.wear.WearTransportProvider
import dev.roadsense.wear.huawei.BridgePolicy
import dev.roadsense.wear.huawei.HuaweiWearEngineAdapter
import java.io.File
import java.util.concurrent.Executors

class MainActivity : AppCompatActivity() {

    private lateinit var hudRoot: ScrollView
    private lateinit var statusBanner: TextView
    private lateinit var speedValueText: TextView
    private lateinit var safeDistanceText: TextView
    private lateinit var limitValueText: TextView
    private lateinit var roadBadgesText: TextView
    private lateinit var avgSpeedBanner: TextView
    private lateinit var qcvnSignView: QcvnSignView
    private lateinit var coastDownArcView: CoastDownArcView
    private lateinit var coastDownHintText: TextView
    private lateinit var upcomingAlertText: TextView
    private lateinit var watchBridgeText: TextView
    private lateinit var secondaryPanel: LinearLayout
    private lateinit var vehicleSpinner: Spinner
    private lateinit var toggleDriveButton: Button
    private lateinit var demoReplayButton: Button
    private lateinit var mirrorHudButton: Button
    private lateinit var quietFamilyButton: Button
    private lateinit var wetRoadButton: Button
    private lateinit var quickPinButton: Button
    private lateinit var eventLogText: TextView

    private var controller: FreeDriveController? = null
    private var speaker: VoiceAlertSpeaker? = null
    private var engineHandle: dev.roadsense.android.core.NativeRoadSenseEngine? = null
    private var quickPinStore: QuickPinStore? = null
    private var drivingActive = false
    private var mirrorHudEnabled = false
    private var wetRoadEnabled = false
    private var lastLat = 10.8050
    private var lastLon = 106.7000
    private var lastHeading = 0
    private var lastSpeed = 0
    private val replayExecutor = Executors.newSingleThreadExecutor()

    private val vehicleClasses = listOf(
        "car_light" to "Ô tô con / tải <= 3,5 tấn",
        "heavy" to "Ô tô > 28 chỗ / tải > 3,5 tấn",
        "bus_tractor_special" to "Xe buýt / đầu kéo sơ-mi rơ-moóc",
        "trailer_tank_mixer" to "Kéo rơ-moóc / xi-téc / trộn bê tông",
        "moped" to "Xe gắn máy / xe máy chuyên dùng"
    )

    private val locationListener = LiveLocationBus.Listener { ts, lat, lon, spd, heading, acc ->
        lastLat = lat
        lastLon = lon
        lastHeading = heading.toInt()
        lastSpeed = spd.toInt()
        val snap = controller?.onLocationFix(ts, lat, lon, spd, heading, acc) ?: return@Listener
        runOnUiThread { renderHud(snap) }
    }

    private val permissionLauncher = registerForActivityResult(
        ActivityResultContracts.RequestMultiplePermissions()
    ) { grants ->
        val fineGranted = grants[Manifest.permission.ACCESS_FINE_LOCATION] == true
        if (fineGranted) {
            startFreeDriveService()
        } else {
            statusBanner.text = "Chưa có quyền GPS — vẫn có thể chạy thử GPX CT.01"
        }
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContentView(R.layout.activity_main)

        hudRoot = findViewById(R.id.hudRoot)
        statusBanner = findViewById(R.id.statusBanner)
        speedValueText = findViewById(R.id.speedValueText)
        safeDistanceText = findViewById(R.id.safeDistanceText)
        limitValueText = findViewById(R.id.limitValueText)
        roadBadgesText = findViewById(R.id.roadBadgesText)
        avgSpeedBanner = findViewById(R.id.avgSpeedBanner)
        qcvnSignView = findViewById(R.id.qcvnSignView)
        coastDownArcView = findViewById(R.id.coastDownArcView)
        coastDownHintText = findViewById(R.id.coastDownHintText)
        upcomingAlertText = findViewById(R.id.upcomingAlertText)
        watchBridgeText = findViewById(R.id.watchBridgeText)
        secondaryPanel = findViewById(R.id.secondaryPanel)
        vehicleSpinner = findViewById(R.id.vehicleSpinner)
        toggleDriveButton = findViewById(R.id.toggleDriveButton)
        demoReplayButton = findViewById(R.id.demoReplayButton)
        mirrorHudButton = findViewById(R.id.mirrorHudButton)
        quietFamilyButton = findViewById(R.id.quietFamilyButton)
        wetRoadButton = findViewById(R.id.wetRoadButton)
        quickPinButton = findViewById(R.id.quickPinButton)
        eventLogText = findViewById(R.id.eventLogText)

        quickPinStore = QuickPinStore(File(filesDir, "quick_pins.jsonl"))
        qcvnSignView.renderSign("none", null)
        coastDownArcView.renderProgress(0, "watch", "OK")

        setupVehicleSpinner()
        setupEngine()
        setupActions()
        LiveLocationBus.register(locationListener)
    }

    override fun onDestroy() {
        LiveLocationBus.unregister(locationListener)
        replayExecutor.shutdownNow()
        engineHandle?.close()
        speaker?.close()
        super.onDestroy()
    }

    private fun setupVehicleSpinner() {
        val adapter = ArrayAdapter(
            this,
            android.R.layout.simple_spinner_dropdown_item,
            vehicleClasses.map { it.second }
        )
        vehicleSpinner.adapter = adapter
        vehicleSpinner.onItemSelectedListener = object : AdapterView.OnItemSelectedListener {
            override fun onItemSelected(parent: AdapterView<*>?, view: View?, position: Int, id: Long) {
                val code = vehicleClasses[position].first
                controller?.changeVehicle(code)
            }

            override fun onNothingSelected(parent: AdapterView<*>?) = Unit
        }
    }

    private fun setupEngine() {
        speaker = AndroidTtsVoiceAlertSpeaker(this)
        val wearBridge = HuaweiWearEngineAdapter(
            transport = WearTransportProvider.create(this),
            policy = BridgePolicy(watchCertFingerprintSha256 = "REGISTER_APPGALLERY_SHA256")
        )
        WearTransportProvider.requestPermissionsIfSupported(this) { granted ->
            runOnUiThread {
                if (granted) {
                    watchBridgeText.text = "Huawei Wear Engine: Đã cấp quyền DEVICE_MANAGER & NOTIFY"
                }
            }
        }

        val packsRoot = File(getExternalFilesDir(null), "packs")
        val verifiedPack = packsRoot.listFiles()
            ?.firstOrNull { it.isDirectory && File(it, "manifest.json").isFile }
            ?.let { runCatching { ProvincePackManager.verifyPack(it) }.getOrNull() }

        runCatching {
            val nativeEngine = if (verifiedPack != null) {
                statusBanner.text = "Gói tỉnh offline: ${verifiedPack.manifest.provinceName} (${verifiedPack.manifest.signCount} biển)"
                RoadSenseNativeBridge.openFromFiles(
                    verifiedPack.roadsFile.absolutePath,
                    verifiedPack.signsFile.absolutePath,
                    vehicleClasses[vehicleSpinner.selectedItemPosition].first,
                    false
                )
            } else {
                val roadsJson = assets.open("demo/ct01-roads.geojson").bufferedReader().use { it.readText() }
                val signsJson = assets.open("demo/ct01-signs.geojson").bufferedReader().use { it.readText() }
                statusBanner.text = "Dữ liệu mẫu CT.01 (offline assets) • Rust FFI v${RoadSenseNativeBridge.nativeVersion()}"
                RoadSenseNativeBridge.openFromJson(
                    roadsJson,
                    signsJson,
                    vehicleClasses[vehicleSpinner.selectedItemPosition].first,
                    false
                )
            }
            engineHandle = nativeEngine
            controller = FreeDriveController(nativeEngine, wearBridge, speaker ?: dev.roadsense.android.drive.NoOpVoiceAlertSpeaker)
        }.onFailure { err ->
            statusBanner.text = "Không nạp được libroadsense_ffi.so: ${err.message}"
        }
    }

    private fun setupActions() {
        toggleDriveButton.setOnClickListener {
            if (drivingActive) {
                stopService(Intent(this, FreeDriveForegroundService::class.java))
                drivingActive = false
                toggleDriveButton.setText(R.string.free_drive_start)
            } else {
                requestPermissionsAndStart()
            }
        }

        demoReplayButton.setOnClickListener {
            val gpxXml = assets.open("demo/ct01-track.gpx").bufferedReader().use { it.readText() }
            val points = GpxTrackParser.parseString(gpxXml)
            replayExecutor.execute {
                for (pt in points) {
                    lastLat = pt.lat
                    lastLon = pt.lon
                    lastHeading = pt.headingDeg.toInt()
                    lastSpeed = pt.speedKmh.toInt()
                    val snap = controller?.onLocationFix(
                        pt.timestampMs,
                        pt.lat,
                        pt.lon,
                        pt.speedKmh,
                        pt.headingDeg,
                        pt.accuracyM
                    ) ?: break
                    runOnUiThread { renderHud(snap) }
                    Thread.sleep(300)
                }
            }
        }

        mirrorHudButton.setOnClickListener {
            mirrorHudEnabled = !mirrorHudEnabled
            hudRoot.scaleX = if (mirrorHudEnabled) -1f else 1f
            secondaryPanel.visibility = if (mirrorHudEnabled) View.GONE else View.VISIBLE
            hudRoot.setBackgroundColor(if (mirrorHudEnabled) Color.BLACK else Color.parseColor("#0E1116"))
            mirrorHudButton.text = if (mirrorHudEnabled) "Tắt Kính lái" else getString(R.string.btn_mirror_hud)
        }

        quietFamilyButton.setOnClickListener {
            val c = controller ?: return@setOnClickListener
            c.quietWatchOnlyMode = !c.quietWatchOnlyMode
            quietFamilyButton.text = if (c.quietWatchOnlyMode) "Ngủ: BẬT" else getString(R.string.btn_quiet_family)
            statusBanner.text = if (c.quietWatchOnlyMode) {
                "Chế độ Gia đình đang ngủ: Tắt loa TTS, chỉ rung đồng hồ"
            } else {
                "Đã bật lại giọng nói cảnh báo tiếng Việt"
            }
        }

        wetRoadButton.setOnClickListener {
            wetRoadEnabled = !wetRoadEnabled
            controller?.setWetRoad(wetRoadEnabled)
            wetRoadButton.text = if (wetRoadEnabled) "Mưa: BẬT" else getString(R.string.btn_wet_road)
            statusBanner.text = if (wetRoadEnabled) {
                "Đường trơn/mưa: Tự tăng +30% cự ly an toàn Điều 11"
            } else {
                "Mặt đường khô ráo (Điều 11 tiêu chuẩn)"
            }
        }

        quickPinButton.setOnClickListener {
            val store = quickPinStore ?: return@setOnClickListener
            val pin = store.appendPin(
                timestampMs = System.currentTimeMillis(),
                lat = lastLat,
                lon = lastLon,
                bearingDeg = lastHeading,
                speedKmh = lastSpeed
            )
            val total = store.listPins().size
            statusBanner.text = "Đã ghim ${pin.id} (Tổng $total điểm nháp chờ kiểm duyệt)"
        }
    }

    private fun requestPermissionsAndStart() {
        val perms = mutableListOf(
            Manifest.permission.ACCESS_FINE_LOCATION,
            Manifest.permission.ACCESS_COARSE_LOCATION
        )
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            perms += Manifest.permission.POST_NOTIFICATIONS
        }
        val missing = perms.filter {
            ContextCompat.checkSelfPermission(this, it) != PackageManager.PERMISSION_GRANTED
        }
        if (missing.isEmpty()) {
            startFreeDriveService()
        } else {
            permissionLauncher.launch(missing.toTypedArray())
        }
    }

    private fun startFreeDriveService() {
        val intent = Intent(this, FreeDriveForegroundService::class.java)
        ContextCompat.startForegroundService(this, intent)
        drivingActive = true
        toggleDriveButton.setText(R.string.free_drive_stop)
        statusBanner.text = "Đang chạy Lái tự do (Foreground GPS)"
    }

    private fun renderHud(snap: FreeDriveHudSnapshot) {
        speedValueText.text = snap.speedKmh.toString()
        limitValueText.text = snap.speedLimitKmh?.toString() ?: "--"

        val safeStr = snap.safeDistanceM?.let { d ->
            if (snap.wetRoad) "Điều 11 (Mưa): ≥ $d m" else "Điều 11: ≥ $d m"
        } ?: if (snap.wetRoad) "Đường trơn (+30%)" else "Điều 11: --"
        safeDistanceText.text = "km/h • $safeStr"

        val bg = when {
            mirrorHudEnabled && snap.alertLevel < 3 -> Color.BLACK
            snap.alertLevel == 3 -> Color.parseColor("#5C0000")
            snap.alertLevel == 2 -> Color.parseColor("#2B1C00")
            else -> Color.parseColor("#0E1116")
        }
        hudRoot.setBackgroundColor(bg)

        val badges = mutableListOf<String>()
        badges += if (snap.inUrban) "Khu đông dân cư" else "Ngoài khu đông dân cư"
        if (snap.noOvertaking) badges += "Cấm vượt"
        if (snap.wetRoad) badges += "Đường trơn"
        if (snap.quietWatchOnlyMode) badges += "Chỉ rung đồng hồ"
        if (snap.gpsDegraded) badges += "GPS yếu (suy diễn)"
        roadBadgesText.text = badges.joinToString(" • ")

        val avgZone = snap.averageSpeedZone
        if (avgZone != null) {
            avgSpeedBanner.visibility = View.VISIBLE
            avgSpeedBanner.text = "Đo TB (${avgZone.sectionId}): TB ${avgZone.currentAvgKmh}/${avgZone.limitKmh} km/h • Còn ${avgZone.remainingM} m • Nên giữ ≤ ${avgZone.recommendedKmh} km/h"
            avgSpeedBanner.setTextColor(
                if (avgZone.isOverLimit) Color.parseColor("#FF8A80") else Color.parseColor("#80DEEA")
            )
        } else {
            avgSpeedBanner.visibility = View.GONE
        }

        val nxt = snap.primaryUpcoming
        if (nxt != null) {
            val valSuffix = if (nxt.value != null) " (${nxt.value.toInt()} km/h)" else ""
            upcomingAlertText.text = "Phía trước ${nxt.distanceM} m: ${nxt.kind}$valSuffix"
            qcvnSignView.renderSign(nxt.kind, nxt.value?.toInt(), nxt.qcvnCode)
        } else {
            upcomingAlertText.text = "Không có biển báo gần phía trước"
            qcvnSignView.renderSign(if (snap.speedLimitKmh != null) "speed_limit" else "none", snap.speedLimitKmh)
        }

        val cd = snap.coastDown
        if (cd != null) {
            coastDownArcView.renderProgress(cd.progressPct, cd.urgency, "${cd.targetKmh}")
            coastDownHintText.text = "${cd.hintVi} • Nhịp rung: ${snap.hapticPattern}"
        } else {
            coastDownArcView.renderProgress(0, "watch", snap.speedLimitKmh?.toString() ?: "OK")
            coastDownHintText.text = "Nhịp rung: ${snap.hapticPattern}"
        }

        snap.watchDelivery?.let { outcome ->
            watchBridgeText.text = "Huawei Watch [${outcome.channel}] (${outcome.payloadBytes} B): ${outcome.reason ?: "OK"}"
        }

        if (snap.latestEvents.isNotEmpty()) {
            eventLogText.text = snap.latestEvents.joinToString("\n") { "• ${it.messageVi}" }
        }
    }
}
