package dev.roadsense.android.ui

import android.Manifest
import android.app.Activity
import android.app.AlertDialog
import android.app.PictureInPictureParams
import android.content.Intent
import android.content.pm.PackageManager
import android.content.res.Configuration
import android.graphics.Color
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.provider.Settings
import android.util.Rational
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
import dev.roadsense.android.data.AutoProvinceSwitcher
import dev.roadsense.android.data.InstalledProvinceBBox
import dev.roadsense.android.data.MapStyleValidator
import dev.roadsense.android.data.ProvincePackManager
import dev.roadsense.android.data.ProvincePackRepository
import dev.roadsense.android.data.QuickPinStore
import dev.roadsense.android.drive.AndroidTtsVoiceAlertSpeaker
import dev.roadsense.android.drive.FreeDriveController
import dev.roadsense.android.drive.FreeDriveHudSnapshot
import dev.roadsense.android.drive.GpxTrackParser
import dev.roadsense.android.drive.NoOpVoiceAlertSpeaker
import dev.roadsense.android.drive.VoiceAlertSpeaker
import dev.roadsense.android.service.FloatingBubbleHudService
import dev.roadsense.android.service.FreeDriveForegroundService
import dev.roadsense.android.service.HudSnapshotBus
import dev.roadsense.android.service.LiveLocationBus
import dev.roadsense.android.wear.WearTransportProvider
import dev.roadsense.wear.huawei.BridgePolicy
import dev.roadsense.wear.huawei.HuaweiWearEngineAdapter
import java.io.File
import java.util.concurrent.Executors
import java.util.zip.GZIPInputStream

class MainActivity : AppCompatActivity() {

    private lateinit var hudRoot: ScrollView
    private lateinit var statusBanner: TextView
    private lateinit var speedValueText: TextView
    private lateinit var safeDistanceText: TextView
    private lateinit var limitValueText: TextView
    private lateinit var roadBadgesText: TextView
    private lateinit var avgSpeedBanner: TextView
    private lateinit var tacticalMapView: TacticalMapView
    private lateinit var qcvnSignView: QcvnSignView
    private lateinit var coastDownArcView: CoastDownArcView
    private lateinit var coastDownHintText: TextView
    private lateinit var upcomingAlertText: TextView
    private lateinit var watchBridgeText: TextView
    private lateinit var quickActionRow: LinearLayout
    private lateinit var secondaryPanel: LinearLayout
    private lateinit var vehicleSpinner: Spinner
    private lateinit var toggleDriveButton: Button
    private lateinit var demoReplayButton: Button
    private lateinit var mirrorHudButton: Button
    private lateinit var quietFamilyButton: Button
    private lateinit var wetRoadButton: Button
    private lateinit var quickPinButton: Button
    private lateinit var pipModeButton: Button
    private lateinit var floatingBubbleButton: Button
    private lateinit var mapToggleButton: Button
    private lateinit var tripScorecardButton: Button
    private lateinit var provincesButton: Button
    private lateinit var reviewPinsButton: Button
    private lateinit var eventLogText: TextView

    private var controller: FreeDriveController? = null
    private var speaker: VoiceAlertSpeaker? = null
    private var engineHandle: dev.roadsense.android.core.NativeRoadSenseEngine? = null
    private var wearBridge: HuaweiWearEngineAdapter? = null
    private var provinceSwitcher: AutoProvinceSwitcher? = null
    private var quickPinStore: QuickPinStore? = null
    private var drivingActive = false
    private var mirrorHudEnabled = false
    private var wetRoadEnabled = false
    private var mapVisible = false
    private var lastLat = 10.8050
    private var lastLon = 106.7000
    private var lastHeading = 0.0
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
        lastHeading = heading
        lastSpeed = spd.toInt()
        maybeAutoSwitchProvince(lat, lon)
        val snap = controller?.onLocationFix(ts, lat, lon, spd, heading, acc) ?: return@Listener
        HudSnapshotBus.publish(snap)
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

    private val provincePickerLauncher = registerForActivityResult(
        ActivityResultContracts.StartActivityForResult()
    ) { res ->
        if (res.resultCode == Activity.RESULT_OK) {
            val packPath = res.data?.getStringExtra(ProvinceManagerActivity.EXTRA_SELECTED_PACK_DIR)
            if (!packPath.isNullOrBlank()) {
                loadVerifiedPack(File(packPath))
            }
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
        tacticalMapView = findViewById(R.id.tacticalMapView)
        qcvnSignView = findViewById(R.id.qcvnSignView)
        coastDownArcView = findViewById(R.id.coastDownArcView)
        coastDownHintText = findViewById(R.id.coastDownHintText)
        upcomingAlertText = findViewById(R.id.upcomingAlertText)
        watchBridgeText = findViewById(R.id.watchBridgeText)
        quickActionRow = findViewById(R.id.quickActionRow)
        secondaryPanel = findViewById(R.id.secondaryPanel)
        vehicleSpinner = findViewById(R.id.vehicleSpinner)
        toggleDriveButton = findViewById(R.id.toggleDriveButton)
        demoReplayButton = findViewById(R.id.demoReplayButton)
        mirrorHudButton = findViewById(R.id.mirrorHudButton)
        quietFamilyButton = findViewById(R.id.quietFamilyButton)
        wetRoadButton = findViewById(R.id.wetRoadButton)
        quickPinButton = findViewById(R.id.quickPinButton)
        pipModeButton = findViewById(R.id.pipModeButton)
        floatingBubbleButton = findViewById(R.id.floatingBubbleButton)
        mapToggleButton = findViewById(R.id.mapToggleButton)
        tripScorecardButton = findViewById(R.id.tripScorecardButton)
        provincesButton = findViewById(R.id.provincesButton)
        reviewPinsButton = findViewById(R.id.reviewPinsButton)
        eventLogText = findViewById(R.id.eventLogText)

        quickPinStore = QuickPinStore(File(filesDir, "quick_pins.jsonl"))
        qcvnSignView.renderSign("none", null)
        coastDownArcView.renderProgress(0, "watch", "OK")

        runCatching {
            val styleRaw = assets.open("map-style-vn.json").bufferedReader().use { it.readText() }
            val style = MapStyleValidator.validate(styleRaw)
            tacticalMapView.setAttributionLabel(style.attribution)
        }

        setupVehicleSpinner()
        setupEngine()
        setupActions()
        applyCarUiModeIfActive(resources.configuration.uiMode)
        LiveLocationBus.register(locationListener)
    }

    override fun onDestroy() {
        LiveLocationBus.unregister(locationListener)
        replayExecutor.shutdownNow()
        engineHandle?.close()
        speaker?.close()
        super.onDestroy()
    }

    override fun onConfigurationChanged(newConfig: Configuration) {
        super.onConfigurationChanged(newConfig)
        applyCarUiModeIfActive(newConfig.uiMode)
    }

    override fun onPictureInPictureModeChanged(
        isInPictureInPictureMode: Boolean,
        newConfig: Configuration
    ) {
        super.onPictureInPictureModeChanged(isInPictureInPictureMode, newConfig)
        val vis = if (isInPictureInPictureMode) View.GONE else View.VISIBLE
        quickActionRow.visibility = vis
        secondaryPanel.visibility = if (isInPictureInPictureMode || mirrorHudEnabled) View.GONE else View.VISIBLE
        watchBridgeText.visibility = vis
        tacticalMapView.visibility = if (!isInPictureInPictureMode && mapVisible) View.VISIBLE else View.GONE
    }

    private fun applyCarUiModeIfActive(uiMode: Int) {
        if (CarHudPresenter.isCarUiMode(uiMode)) {
            secondaryPanel.visibility = View.GONE
            statusBanner.text = "Chế độ Màn hình Ô tô (Car UI) • Chỉ thao tác tối giản"
        }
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
        val bridge = HuaweiWearEngineAdapter(
            transport = WearTransportProvider.create(this),
            policy = BridgePolicy(watchCertFingerprintSha256 = "REGISTER_APPGALLERY_SHA256")
        )
        wearBridge = bridge
        WearTransportProvider.requestPermissionsIfSupported(this) { granted ->
            runOnUiThread {
                if (granted) {
                    watchBridgeText.text = "Huawei Wear Engine: Đã cấp quyền DEVICE_MANAGER & NOTIFY"
                }
            }
        }

        val packsRoot = File(getExternalFilesDir(null), "packs")
        val installed = ProvincePackRepository.listInstalledPacks(packsRoot)
        val bboxList = installed.mapNotNull { info ->
            if (info.bbox.size == 4) {
                InstalledProvinceBBox(
                    iso = info.manifest.provinceIso,
                    name = info.manifest.provinceName,
                    packDir = info.packDir,
                    minLon = info.bbox[0],
                    minLat = info.bbox[1],
                    maxLon = info.bbox[2],
                    maxLat = info.bbox[3]
                )
            } else {
                null
            }
        }
        val firstPackDir = installed.firstOrNull()?.packDir
        provinceSwitcher = AutoProvinceSwitcher(installed.firstOrNull()?.manifest?.provinceIso, bboxList)

        if (firstPackDir != null && loadVerifiedPack(firstPackDir)) {
            return
        }

        runCatching {
            val roadsJson = assets.open("demo/ct01-roads.geojson").bufferedReader().use { it.readText() }
            val signsJson = assets.open("demo/ct01-signs.geojson").bufferedReader().use { it.readText() }
            tacticalMapView.loadGeoJson(roadsJson, signsJson)
            statusBanner.text = "Dữ liệu mẫu CT.01 (offline assets) • Rust FFI v${RoadSenseNativeBridge.nativeVersion()}"
            val nativeEngine = RoadSenseNativeBridge.openFromJson(
                roadsJson,
                signsJson,
                vehicleClasses[vehicleSpinner.selectedItemPosition].first,
                false
            )
            swapEngine(nativeEngine)
        }.onFailure { err ->
            statusBanner.text = "Không nạp được libroadsense_ffi.so: ${err.message}"
        }
    }

    private fun swapEngine(nativeEngine: dev.roadsense.android.core.NativeRoadSenseEngine) {
        val prevHandle = engineHandle
        val prevQuiet = controller?.quietWatchOnlyMode == true
        engineHandle = nativeEngine
        controller = FreeDriveController(
            nativeEngine,
            wearBridge,
            speaker ?: NoOpVoiceAlertSpeaker
        ).apply {
            quietWatchOnlyMode = prevQuiet
            setWetRoad(wetRoadEnabled)
        }
        prevHandle?.close()
    }

    private fun readPackText(file: File): String =
        if (file.name.endsWith(".gz")) {
            GZIPInputStream(file.inputStream()).bufferedReader(Charsets.UTF_8).use { it.readText() }
        } else {
            file.readText(Charsets.UTF_8)
        }

    private fun loadVerifiedPack(packDir: File): Boolean {
        return runCatching {
            val verified = ProvincePackManager.verifyPack(packDir)
            val nativeEngine = RoadSenseNativeBridge.openFromFiles(
                verified.roadsFile.absolutePath,
                verified.signsFile.absolutePath,
                vehicleClasses[vehicleSpinner.selectedItemPosition].first,
                false
            )
            swapEngine(nativeEngine)
            tacticalMapView.loadGeoJson(readPackText(verified.roadsFile), readPackText(verified.signsFile))
            statusBanner.text = "Gói tỉnh offline: ${verified.manifest.provinceName} (${verified.manifest.signCount} biển)"
            true
        }.getOrElse { false }
    }

    private fun maybeAutoSwitchProvince(lat: Double, lon: Double) {
        val decision = provinceSwitcher?.evaluate(lat, lon) ?: return
        runOnUiThread {
            if (loadVerifiedPack(decision.targetPackDir)) {
                statusBanner.text = "Tự động chuyển sang ${decision.targetName} (${decision.targetIso})"
            }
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
                    lastHeading = pt.headingDeg
                    lastSpeed = pt.speedKmh.toInt()
                    val snap = controller?.onLocationFix(
                        pt.timestampMs,
                        pt.lat,
                        pt.lon,
                        pt.speedKmh,
                        pt.headingDeg,
                        pt.accuracyM
                    ) ?: break
                    HudSnapshotBus.publish(snap)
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
                bearingDeg = lastHeading.toInt(),
                speedKmh = lastSpeed
            )
            val total = store.listPins().size
            statusBanner.text = "Đã ghim ${pin.id} (Tổng $total điểm nháp chờ kiểm duyệt)"
        }

        pipModeButton.setOnClickListener {
            val params = PictureInPictureParams.Builder()
                .setAspectRatio(Rational(16, 9))
                .build()
            enterPictureInPictureMode(params)
        }

        floatingBubbleButton.setOnClickListener {
            if (!Settings.canDrawOverlays(this)) {
                val intent = Intent(
                    Settings.ACTION_MANAGE_OVERLAY_PERMISSION,
                    Uri.parse("package:$packageName")
                )
                startActivity(intent)
                statusBanner.text = "Cấp quyền 'Hiển thị trên ứng dụng khác' để dùng Bong bóng nổi trên Google Maps"
                return@setOnClickListener
            }
            startService(Intent(this, FloatingBubbleHudService::class.java))
            statusBanner.text = "Đã bật Bong bóng nổi RoadSense trên màn hình"
        }

        mapToggleButton.setOnClickListener {
            mapVisible = !mapVisible
            tacticalMapView.visibility = if (mapVisible) View.VISIBLE else View.GONE
            mapToggleButton.text = if (mapVisible) "Ẩn bản đồ" else getString(R.string.btn_map_toggle)
        }

        tripScorecardButton.setOnClickListener { showScorecardDialog() }

        provincesButton.setOnClickListener {
            provincePickerLauncher.launch(Intent(this, ProvinceManagerActivity::class.java))
        }

        reviewPinsButton.setOnClickListener {
            startActivity(Intent(this, QuickPinReviewActivity::class.java))
        }
    }

    private fun showScorecardDialog() {
        val sc = controller?.tripScorecard()
        val msg = if (sc == null) {
            "Chưa có dữ liệu điểm GPS trong chuyến đi hiện tại."
        } else {
            "${sc.summaryVi}\n\n" +
                "• Thời gian: ${sc.durationS}s (${sc.fixCount} điểm)\n" +
                "• Vận tốc TB / tối đa: ${sc.avgSpeedKmh} / ${sc.maxSpeedKmh} km/h\n" +
                "• Vượt tốc: ${sc.overspeedEvents} lần (${sc.overspeedDurationS}s)\n" +
                "• Nhả ga êm: ${sc.smoothCoastDowns} • Phanh gấp: ${sc.hardBrakeAdvisories}\n" +
                "• Đo tốc độ TB đạt chuẩn: ${sc.avgSpeedZonesCompliant}/${sc.avgSpeedZonesPassed}"
        }
        AlertDialog.Builder(this)
            .setTitle("Chấm điểm chuyến đi RoadSense")
            .setMessage(msg)
            .setPositiveButton("Xuất GPX ẩn danh (-300m)") { _, _ ->
                val gpx = controller?.exportAnonymizedGpx(300.0).orEmpty()
                val outFile = File(filesDir, "anonymized_trip_${System.currentTimeMillis()}.gpx")
                outFile.writeText(gpx, Charsets.UTF_8)
                statusBanner.text = "Đã lưu GPX ẩn danh (cắt 300 m hai đầu): ${outFile.name}"
            }
            .setNegativeButton("Đóng", null)
            .show()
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
        if (snap.onElevatedWay) badges += "Đường trên cao (L${snap.roadLayer})"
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

        tacticalMapView.updatePoseWithMatchedWay(lastLat, lastLon, lastHeading, snap.matchedWay, snap)

        snap.watchDelivery?.let { outcome ->
            watchBridgeText.text = "Huawei Watch [${outcome.channel}] (${outcome.payloadBytes} B): ${outcome.reason ?: "OK"}"
        }

        if (snap.latestEvents.isNotEmpty()) {
            eventLogText.text = snap.latestEvents.joinToString("\n") { "• ${it.messageVi}" }
        }
    }
}
