package dev.roadsense.android.ui

import android.content.Context
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import android.graphics.RectF
import android.util.AttributeSet
import android.view.View
import kotlin.math.min

/**
 * Vẽ vector biển báo chuẩn QCVN 41:2024 trực tiếp trên Canvas Android:
 * P.127 (biển tròn viền đỏ), R.420/R.421 (khu đông dân cư nền xanh), camera & điểm mở rộng.
 */
class QcvnSignView @JvmOverloads constructor(
    context: Context,
    attrs: AttributeSet? = null,
    defStyleAttr: Int = 0
) : View(context, attrs, defStyleAttr) {

    private var signKind: String = "speed_limit"
    private var valueInt: Int? = null
    private var customLabel: String? = null

    private val fillPaint = Paint(Paint.ANTI_ALIAS_FLAG)
    private val strokePaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        style = Paint.Style.STROKE
    }
    private val textPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        textAlign = Paint.Align.CENTER
        isFakeBoldText = true
    }
    private val rect = RectF()

    fun renderSign(kind: String?, valueKmh: Int?, subText: String? = null) {
        signKind = kind ?: "none"
        valueInt = valueKmh
        customLabel = subText
        invalidate()
    }

    override fun onDraw(canvas: Canvas) {
        super.onDraw(canvas)
        val size = min(width, height).toFloat()
        if (size <= 4f) return

        val cx = width / 2f
        val cy = height / 2f
        val r = size * 0.44f

        when (signKind) {
            "urban_start", "urban_end" -> {
                rect.set(cx - r * 1.04f, cy - r * 0.72f, cx + r * 1.04f, cy + r * 0.72f)
                fillPaint.color = Color.parseColor("#1565C0")
                canvas.drawRoundRect(rect, r * 0.18f, r * 0.18f, fillPaint)
                strokePaint.color = Color.WHITE
                strokePaint.strokeWidth = size * 0.045f
                canvas.drawRoundRect(rect, r * 0.18f, r * 0.18f, strokePaint)

                // Biểu tượng dãy nhà đơn giản trong biển R.420
                fillPaint.color = Color.WHITE
                canvas.drawRect(cx - r * 0.58f, cy - r * 0.08f, cx - r * 0.18f, cy + r * 0.36f, fillPaint)
                canvas.drawRect(cx - r * 0.10f, cy - r * 0.34f, cx + r * 0.24f, cy + r * 0.36f, fillPaint)
                canvas.drawRect(cx + r * 0.32f, cy - r * 0.18f, cx + r * 0.62f, cy + r * 0.36f, fillPaint)

                if (signKind == "urban_end") {
                    strokePaint.color = Color.parseColor("#E53935")
                    strokePaint.strokeWidth = size * 0.09f
                    canvas.drawLine(cx - r * 0.88f, cy + r * 0.58f, cx + r * 0.88f, cy - r * 0.58f, strokePaint)
                }
            }
            "speed_camera", "average_speed_camera" -> {
                fillPaint.color = Color.parseColor("#263238")
                canvas.drawCircle(cx, cy, r, fillPaint)
                strokePaint.color = Color.parseColor("#FFB300")
                strokePaint.strokeWidth = size * 0.075f
                canvas.drawCircle(cx, cy, r * 0.92f, strokePaint)
                textPaint.color = Color.parseColor("#FFD54F")
                textPaint.textSize = size * 0.26f
                val badge = if (signKind == "average_speed_camera") "ĐO TB" else "CAM"
                canvas.drawText(badge, cx, cy + textPaint.textSize * 0.34f, textPaint)
            }
            "toll", "rest_area" -> {
                rect.set(cx - r, cy - r * 0.72f, cx + r, cy + r * 0.72f)
                fillPaint.color = if (signKind == "toll") Color.parseColor("#00695C") else Color.parseColor("#1E88E5")
                canvas.drawRoundRect(rect, r * 0.2f, r * 0.2f, fillPaint)
                strokePaint.color = Color.WHITE
                strokePaint.strokeWidth = size * 0.045f
                canvas.drawRoundRect(rect, r * 0.2f, r * 0.2f, strokePaint)
                textPaint.color = Color.WHITE
                textPaint.textSize = size * 0.24f
                val label = if (signKind == "toll") "PHÍ" else "TRẠM"
                canvas.drawText(label, cx, cy + textPaint.textSize * 0.34f, textPaint)
            }
            "speed_limit_end", "no_overtaking_end", "restriction_end_all" -> {
                fillPaint.color = Color.WHITE
                canvas.drawCircle(cx, cy, r, fillPaint)
                strokePaint.color = Color.parseColor("#37474F")
                strokePaint.strokeWidth = size * 0.055f
                canvas.drawCircle(cx, cy, r * 0.94f, strokePaint)
                strokePaint.strokeWidth = size * 0.09f
                canvas.drawLine(cx - r * 0.56f, cy + r * 0.56f, cx + r * 0.56f, cy - r * 0.56f, strokePaint)
            }
            "none" -> {
                fillPaint.color = Color.parseColor("#1B222C")
                canvas.drawCircle(cx, cy, r, fillPaint)
                strokePaint.color = Color.parseColor("#546E7A")
                strokePaint.strokeWidth = size * 0.06f
                canvas.drawCircle(cx, cy, r * 0.92f, strokePaint)
                textPaint.color = Color.parseColor("#B0BEC5")
                textPaint.textSize = size * 0.34f
                canvas.drawText("--", cx, cy + textPaint.textSize * 0.34f, textPaint)
            }
            else -> {
                // P.127 tốc độ hoặc biển cấm viền đỏ QCVN 41
                fillPaint.color = Color.WHITE
                canvas.drawCircle(cx, cy, r * 0.92f, fillPaint)
                strokePaint.color = Color.parseColor("#E53935")
                strokePaint.strokeWidth = size * 0.13f
                canvas.drawCircle(cx, cy, r * 0.86f, strokePaint)

                textPaint.color = Color.parseColor("#111111")
                val label = when {
                    valueInt != null -> valueInt.toString()
                    !customLabel.isNullOrBlank() -> customLabel!!
                    signKind == "no_overtaking" -> "CV"
                    signKind == "no_turn" || signKind == "no_u_turn" -> "CẤM"
                    else -> "!"
                }
                textPaint.textSize = if (label.length >= 3) size * 0.30f else size * 0.37f
                canvas.drawText(label, cx, cy + textPaint.textSize * 0.35f, textPaint)
            }
        }
    }
}
