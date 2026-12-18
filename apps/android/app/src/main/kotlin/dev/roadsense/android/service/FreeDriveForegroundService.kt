package dev.roadsense.android.service

import android.Manifest
import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.Service
import android.content.Intent
import android.content.pm.PackageManager
import android.content.pm.ServiceInfo
import android.location.Location
import android.location.LocationManager
import android.os.IBinder
import androidx.core.app.NotificationCompat
import androidx.core.app.ServiceCompat
import androidx.core.content.ContextCompat
import androidx.core.location.LocationListenerCompat
import dev.roadsense.android.R
import java.util.concurrent.CopyOnWriteArraySet

object LiveLocationBus {
    fun interface Listener {
        fun onLocationSample(
            timestampMs: Long,
            lat: Double,
            lon: Double,
            speedKmh: Double,
            headingDeg: Double,
            accuracyM: Double
        )
    }

    private val listeners = CopyOnWriteArraySet<Listener>()

    fun register(listener: Listener) {
        listeners += listener
    }

    fun unregister(listener: Listener) {
        listeners -= listener
    }

    fun dispatch(
        timestampMs: Long,
        lat: Double,
        lon: Double,
        speedKmh: Double,
        headingDeg: Double,
        accuracyM: Double
    ) {
        for (l in listeners) {
            l.onLocationSample(timestampMs, lat, lon, speedKmh, headingDeg, accuracyM)
        }
    }
}

class FreeDriveForegroundService : Service() {

    private var locationManager: LocationManager? = null

    private val locationListener = LocationListenerCompat { location: Location ->
        val speedKmh = if (location.hasSpeed()) location.speed * 3.6 else 0.0
        val headingDeg = if (location.hasBearing()) location.bearing.toDouble() else 0.0
        val accuracyM = if (location.hasAccuracy()) location.accuracy.toDouble() else 10.0
        LiveLocationBus.dispatch(
            timestampMs = location.time,
            lat = location.latitude,
            lon = location.longitude,
            speedKmh = speedKmh,
            headingDeg = headingDeg,
            accuracyM = accuracyM
        )
    }

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onCreate() {
        super.onCreate()
        createChannel()
        locationManager = getSystemService(LocationManager::class.java)
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        val notification = buildNotification()
        ServiceCompat.startForeground(
            this,
            NOTIFICATION_ID,
            notification,
            ServiceInfo.FOREGROUND_SERVICE_TYPE_LOCATION
        )
        startLocationUpdatesIfGranted()
        return START_STICKY
    }

    override fun onDestroy() {
        locationManager?.removeUpdates(locationListener)
        super.onDestroy()
    }

    private fun startLocationUpdatesIfGranted() {
        val granted = ContextCompat.checkSelfPermission(
            this,
            Manifest.permission.ACCESS_FINE_LOCATION
        ) == PackageManager.PERMISSION_GRANTED
        if (!granted) return

        val mgr = locationManager ?: return
        val provider = if (mgr.isProviderEnabled(LocationManager.GPS_PROVIDER)) {
            LocationManager.GPS_PROVIDER
        } else {
            LocationManager.FUSED_PROVIDER
        }
        runCatching {
            mgr.requestLocationUpdates(provider, 1_000L, 2.0f, locationListener)
        }
    }

    private fun createChannel() {
        val mgr = getSystemService(NotificationManager::class.java) ?: return
        val channel = NotificationChannel(
            CHANNEL_ID,
            getString(R.string.foreground_channel_name),
            NotificationManager.IMPORTANCE_LOW
        )
        mgr.createNotificationChannel(channel)
    }

    private fun buildNotification(): Notification {
        return NotificationCompat.Builder(this, CHANNEL_ID)
            .setSmallIcon(android.R.drawable.ic_menu_compass)
            .setContentTitle(getString(R.string.foreground_notif_title))
            .setContentText(getString(R.string.foreground_notif_body))
            .setOngoing(true)
            .build()
    }

    companion object {
        private const val CHANNEL_ID = "roadsense_free_drive"
        private const val NOTIFICATION_ID = 4101
    }
}
