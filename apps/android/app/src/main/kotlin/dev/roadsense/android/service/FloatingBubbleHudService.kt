package dev.roadsense.android.service

import android.app.Service
import android.content.Intent
import android.graphics.Color
import android.graphics.PixelFormat
import android.graphics.drawable.GradientDrawable
import android.os.IBinder
import android.view.Gravity
import android.view.MotionEvent
import android.view.View
import android.view.WindowManager
import android.widget.LinearLayout
import android.widget.TextView
import dev.roadsense.android.drive.FreeDriveHudSnapshot
import dev.roadsense.android.ui.FloatingBubbleFormatter
import dev.roadsense.android.ui.MainActivity
import java.util.concurrent.CopyOnWriteArraySet
import kotlin.math.abs

object HudSnapshotBus {
    fun interface Listener {
        fun onSnapshot(snap: FreeDriveHudSnapshot)
    }

    private val listeners = CopyOnWriteArraySet<Listener>()

    @Volatile
    var latest: FreeDriveHudSnapshot? = null
        private set

    fun register(listener: Listener) {
        listeners += listener
        latest?.let { listener.onSnapshot(it) }
    }

    fun unregister(listener: Listener) {
        listeners -= listener
    }

    fun publish(snapshot: FreeDriveHudSnapshot) {
        latest = snapshot
        for (l in listeners) {
            l.onSnapshot(snapshot)
        }
    }
}

/**
 * Cửa sổ bong bóng nổi (`SYSTEM_ALERT_WINDOW`) chạy đè lên Google Maps / Grab
 * hiển thị tốc độ, biển giới hạn và khoảng cách biển tiếp theo mà không chặn chạm bản đồ bên dưới.
 */
class FloatingBubbleHudService : Service() {

    private var windowManager: WindowManager? = null
    private var rootBubble: LinearLayout? = null
    private lateinit var speedTxt: TextView
    private lateinit var limitTxt: TextView
    private lateinit var nextTxt: TextView
    private lateinit var layoutParams: WindowManager.LayoutParams

    private val busListener = HudSnapshotBus.Listener { snap ->
        rootBubble?.post { applyState(snap) }
    }

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onCreate() {
        super.onCreate()
        windowManager = getSystemService(WindowManager::class.java)

        val density = resources.displayMetrics.density
        val padH = (12 * density).toInt()
        val padV = (8 * density).toInt()

        val pill = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER_VERTICAL
            setPadding(padH, padV, padH, padV)
            background = GradientDrawable().apply {
                shape = GradientDrawable.RECTANGLE
                cornerRadius = 24 * density
                setColor(Color.parseColor("#111827"))
                setStroke((2 * density).toInt(), Color.parseColor("#38BDF8"))
            }
        }

        speedTxt = TextView(this).apply {
            text = "--"
            textSize = 24f
            setTextColor(Color.WHITE)
            paint.isFakeBoldText = true
        }
        limitTxt = TextView(this).apply {
            text = "--"
            textSize = 18f
            setTextColor(Color.BLACK)
            paint.isFakeBoldText = true
            gravity = Gravity.CENTER
            val size = (42 * density).toInt()
            layoutParams = LinearLayout.LayoutParams(size, size).apply {
                marginStart = (10 * density).toInt()
                marginEnd = (10 * density).toInt()
            }
            background = GradientDrawable().apply {
                shape = GradientDrawable.OVAL
                setColor(Color.WHITE)
                setStroke((4 * density).toInt(), Color.parseColor("#E53935"))
            }
        }
        val rightCol = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
        }
        nextTxt = TextView(this).apply {
            text = "RoadSense"
            textSize = 12f
            setTextColor(Color.parseColor("#FFD54F"))
        }
        val closeTxt = TextView(this).apply {
            text = "✕ Đóng"
            textSize = 11f
            setTextColor(Color.parseColor("#B0BEC5"))
            setOnClickListener { stopSelf() }
        }
        rightCol.addView(nextTxt)
        rightCol.addView(closeTxt)

        pill.addView(speedTxt)
        pill.addView(limitTxt)
        pill.addView(rightCol)

        layoutParams = WindowManager.LayoutParams(
            WindowManager.LayoutParams.WRAP_CONTENT,
            WindowManager.LayoutParams.WRAP_CONTENT,
            WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY,
            WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE or WindowManager.LayoutParams.FLAG_LAYOUT_IN_SCREEN,
            PixelFormat.TRANSLUCENT
        ).apply {
            gravity = Gravity.TOP or Gravity.START
            x = (16 * density).toInt()
            y = (120 * density).toInt()
        }

        installDragAndTap(pill)
        rootBubble = pill
        runCatching {
            windowManager?.addView(pill, layoutParams)
        }
        HudSnapshotBus.register(busListener)
    }

    override fun onDestroy() {
        HudSnapshotBus.unregister(busListener)
        rootBubble?.let { v ->
            runCatching { windowManager?.removeView(v) }
        }
        rootBubble = null
        super.onDestroy()
    }

    private fun applyState(snap: FreeDriveHudSnapshot) {
        val ui = FloatingBubbleFormatter.format(snap)
        speedTxt.text = ui.speedText
        limitTxt.text = ui.limitText
        nextTxt.text = ui.nextAlertText
        val density = resources.displayMetrics.density
        val bg = rootBubble?.background as? GradientDrawable ?: return
        bg.setColor(Color.parseColor(ui.bgColorHex))
        bg.setStroke((2 * density).toInt(), Color.parseColor(ui.borderColorHex))
    }

    private fun installDragAndTap(view: View) {
        var initX = 0
        var initY = 0
        var touchX = 0f
        var touchY = 0f
        var moved = false

        view.setOnTouchListener { _, ev ->
            when (ev.action) {
                MotionEvent.ACTION_DOWN -> {
                    initX = layoutParams.x
                    initY = layoutParams.y
                    touchX = ev.rawX
                    touchY = ev.rawY
                    moved = false
                    true
                }
                MotionEvent.ACTION_MOVE -> {
                    val dx = (ev.rawX - touchX).toInt()
                    val dy = (ev.rawY - touchY).toInt()
                    if (abs(dx) > 8 || abs(dy) > 8) moved = true
                    layoutParams.x = initX + dx
                    layoutParams.y = initY + dy
                    windowManager?.updateViewLayout(view, layoutParams)
                    true
                }
                MotionEvent.ACTION_UP -> {
                    if (!moved) {
                        val openMain = Intent(this, MainActivity::class.java).apply {
                            addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_SINGLE_TOP)
                        }
                        startActivity(openMain)
                    }
                    true
                }
                else -> false
            }
        }
    }
}
