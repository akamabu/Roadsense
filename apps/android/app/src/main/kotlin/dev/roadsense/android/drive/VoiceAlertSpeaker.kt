package dev.roadsense.android.drive

import android.content.Context
import android.speech.tts.TextToSpeech
import java.io.Closeable
import java.util.Locale

interface VoiceAlertSpeaker : Closeable {
    fun speak(text: String, urgent: Boolean)
}

object NoOpVoiceAlertSpeaker : VoiceAlertSpeaker {
    override fun speak(text: String, urgent: Boolean) = Unit
    override fun close() = Unit
}

class AndroidTtsVoiceAlertSpeaker(context: Context) : VoiceAlertSpeaker {
    @Volatile
    private var ready = false

    private val tts: TextToSpeech = TextToSpeech(context.applicationContext) { status ->
        if (status == TextToSpeech.SUCCESS) {
            ready = true
        }
    }.apply {
        language = Locale("vi", "VN")
    }

    override fun speak(text: String, urgent: Boolean) {
        if (!ready || text.isBlank()) return
        val mode = if (urgent) TextToSpeech.QUEUE_FLUSH else TextToSpeech.QUEUE_ADD
        tts.speak(text, mode, null, "roadsense-${System.currentTimeMillis()}")
    }

    override fun close() {
        ready = false
        tts.stop()
        tts.shutdown()
    }
}
