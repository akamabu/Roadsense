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
 * Vòng cung nhả ga êm (Coast-Down Arc): chuyển màu Xanh -> Hổ phách -> Đỏ theo mức sẵn sàng giảm tốc.
 */
class CoastDownArcView @JvmOverloads constructor(
    context: Context,
    attrs: AttributeSet? = null,
    defStyleAttr: Int = 0
) : View(context, attrs, defStyleAttr) {

    private var progressPct: Int = 0
    private var urgency: String = "watch"
    private var centerText: String = "ÊM"

    private val trackPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        style = Paint.Style.STROKE
        strokeCap = Paint.Cap.ROUND
        color = Color.parseColor("#263238")
    }
    private val progressPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        style = Paint.Style.STROKE
        strokeCap = Paint.Cap.ROUND
    }
    private val labelPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        textAlign = Paint.Align.CENTER
        isFakeBoldText = true
    }
    private val arcRect = RectF()

    fun renderProgress(pct: Int, urgencyLevel: String, targetLabel: String? = null) {
        progressPct = pct.coerceIn(0, 100)
        urgency = urgencyLevel
        centerText = targetLabel ?: if (progressPct > 0) "${progressPct}%" else "OK"
        invalidate()
    }

    override fun onDraw(canvas: Canvas) {
        super.onDraw(canvas)
        val size = min(width, height).toFloat()
        if (size <= 4f) return

        val strokeW = size * 0.11f
        val pad = strokeW / 2f + 4f
        val cx = width / 2f
        val cy = height / 2f
        val half = size / 2f - pad
        arcRect.set(cx - half, cy - half, cx + half, cy + half)

        trackPaint.strokeWidth = strokeW
        progressPaint.strokeWidth = strokeW
        progressPaint.color = when {
            urgency == "brake_now" -> Color.parseColor("#FF5252")
            urgency == "advisory" -> Color.parseColor("#FFB300")
            else -> Color.parseColor("#4CAF50")
        }

        // Vòng cung 240 độ từ 150° tới +240°
        canvas.drawArc(arcRect, 150f, 240f, false, trackPaint)
        val sweep = (progressPct / 100f) * 240f
        if (sweep > 0.5f) {
            canvas.drawArc(arcRect, 150f, sweep, false, progressPaint)
        }

        labelPaint.color = progressPaint.color
        labelPaint.textSize = size * 0.23f
        canvas.drawText(centerText, cx, cy + labelPaint.textSize * 0.35f, labelPaint)
    }
}
