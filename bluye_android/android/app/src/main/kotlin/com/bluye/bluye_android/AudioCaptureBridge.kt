package com.bluye.bluye_android

import android.Manifest
import android.app.Activity
import android.content.Context
import android.content.pm.PackageManager
import android.media.AudioFormat
import android.media.AudioRecord
import android.media.MediaRecorder
import android.os.Handler
import android.os.Looper
import androidx.core.app.ActivityCompat
import androidx.core.content.ContextCompat
import io.flutter.plugin.common.EventChannel
import io.flutter.plugin.common.MethodCall
import io.flutter.plugin.common.MethodChannel
import java.io.ByteArrayOutputStream
import java.nio.ByteBuffer
import java.nio.ByteOrder
import kotlin.concurrent.thread
import kotlin.math.sqrt

/**
 * Native Android 16 kHz mono PCM16 microphone capture with Voice Activity Detection
 * (VAD) matching `VoiceController.tsx` thresholds:
 * - VAD_START = 0.035 RMS
 * - VAD_STOP = 0.018 RMS
 * - VAD_SILENCE_MS = 650ms .. 2000ms adaptive
 * - VAD_MIN_MS = 320ms
 * - VAD_PEAK_MIN = 0.08
 */
class AudioCaptureBridge(private val activity: Activity) :
    MethodChannel.MethodCallHandler,
    EventChannel.StreamHandler {

    companion object {
        const val METHOD_CHANNEL = "bluye/audio_capture"
        const val EVENT_CHANNEL = "bluye/audio_events"
        private const val REQUEST_CODE_AUDIO = 4201
        private const val SAMPLE_RATE = 16000
        private const val VAD_START_RMS = 0.035
        private const val VAD_STOP_RMS = 0.018
        private const val VAD_PEAK_MIN = 0.08
        private const val VAD_MIN_MS = 320L
        private const val VAD_SILENCE_MS = 750L
        private const val VAD_SILENCE_MAX_MS = 2000L
        private const val MAX_LISTEN_MS = 15000L
    }

    private val appContext: Context = activity.applicationContext
    private val mainHandler = Handler(Looper.getMainLooper())

    private var eventSink: EventChannel.EventSink? = null
    private var pendingPermResult: MethodChannel.Result? = null

    @Volatile
    private var capturing = false
    private var captureThread: Thread? = null

    override fun onMethodCall(call: MethodCall, result: MethodChannel.Result) {
        when (call.method) {
            "hasPermission" -> result.success(hasAudioPermission())
            "requestPermission" -> requestPermission(result)
            "startListening" -> {
                if (!hasAudioPermission()) {
                    result.error("PERMISSION_DENIED", "Microphone permission not granted", null)
                    return
                }
                startCapture()
                result.success(true)
            }
            "stopListening" -> {
                stopCapture()
                result.success(true)
            }
            else -> result.notImplemented()
        }
    }

    override fun onListen(arguments: Any?, events: EventChannel.EventSink?) {
        eventSink = events
    }

    override fun onCancel(arguments: Any?) {
        eventSink = null
        stopCapture()
    }

    fun handleRequestPermissionsResult(
        requestCode: Int,
        grantResults: IntArray
    ): Boolean {
        if (requestCode != REQUEST_CODE_AUDIO) return false
        val pending = pendingPermResult
        pendingPermResult = null
        val granted = grantResults.isNotEmpty() &&
            grantResults[0] == PackageManager.PERMISSION_GRANTED
        pending?.success(granted)
        return true
    }

    fun dispose() {
        stopCapture()
        eventSink = null
        pendingPermResult = null
    }

    private fun hasAudioPermission(): Boolean {
        return ContextCompat.checkSelfPermission(
            appContext,
            Manifest.permission.RECORD_AUDIO
        ) == PackageManager.PERMISSION_GRANTED
    }

    private fun requestPermission(result: MethodChannel.Result) {
        if (hasAudioPermission()) {
            result.success(true)
            return
        }
        if (pendingPermResult != null) {
            result.error("IN_PROGRESS", "Audio permission request already in progress", null)
            return
        }
        pendingPermResult = result
        ActivityCompat.requestPermissions(
            activity,
            arrayOf(Manifest.permission.RECORD_AUDIO),
            REQUEST_CODE_AUDIO
        )
    }

    private fun startCapture() {
        stopCapture()
        capturing = true
        captureThread = thread(start = true, name = "BluyeAudioVAD") {
            val minBuf = AudioRecord.getMinBufferSize(
                SAMPLE_RATE,
                AudioFormat.CHANNEL_IN_MONO,
                AudioFormat.ENCODING_PCM_16BIT
            ).coerceAtLeast(3200)

            val recorder = try {
                AudioRecord(
                    MediaRecorder.AudioSource.VOICE_RECOGNITION,
                    SAMPLE_RATE,
                    AudioFormat.CHANNEL_IN_MONO,
                    AudioFormat.ENCODING_PCM_16BIT,
                    minBuf * 2
                )
            } catch (_: SecurityException) {
                emitEvent(mapOf("type" to "error", "message" to "Microphone permission denied"))
                capturing = false
                return@thread
            }

            if (recorder.state != AudioRecord.STATE_INITIALIZED) {
                recorder.release()
                emitEvent(mapOf("type" to "error", "message" to "Failed to initialize microphone"))
                capturing = false
                return@thread
            }

            val pcmOut = ByteArrayOutputStream()
            val preRoll = ArrayDeque<ByteArray>()
            val frameSamples = 480 // 30ms @ 16kHz
            val shortBuf = ShortArray(frameSamples)
            val startAt = System.currentTimeMillis()
            var speechStartedAt = 0L
            var silenceStartedAt = 0L
            var inSpeech = false
            var peakRms = 0.0

            try {
                recorder.startRecording()
                emitEvent(mapOf("type" to "listening_started"))

                while (capturing) {
                    val read = recorder.read(shortBuf, 0, frameSamples)
                    if (read <= 0) continue

                    var sumSq = 0.0
                    for (i in 0 until read) {
                        val norm = shortBuf[i] / 32768.0
                        sumSq += norm * norm
                    }
                    val rms = sqrt(sumSq / read)
                    if (rms > peakRms) peakRms = rms

                    val bytes = ByteArray(read * 2)
                    ByteBuffer.wrap(bytes)
                        .order(ByteOrder.LITTLE_ENDIAN)
                        .asShortBuffer()
                        .put(shortBuf, 0, read)

                    val now = System.currentTimeMillis()
                    if (!inSpeech) {
                        preRoll.addLast(bytes)
                        if (preRoll.size > 10) preRoll.removeFirst()

                        if (rms >= VAD_START_RMS) {
                            inSpeech = true
                            speechStartedAt = now
                            silenceStartedAt = 0L
                            for (chunk in preRoll) {
                                pcmOut.write(chunk)
                            }
                            preRoll.clear()
                            emitEvent(mapOf("type" to "speech_start", "rms" to rms))
                        } else if (now - startAt > MAX_LISTEN_MS) {
                            break
                        }
                    } else {
                        pcmOut.write(bytes)
                        if (rms < VAD_STOP_RMS) {
                            if (silenceStartedAt == 0L) silenceStartedAt = now
                            val speechMs = now - speechStartedAt
                            val adaptiveSilence = (VAD_SILENCE_MS +
                                ((speechMs - 1500L).coerceAtLeast(0L) * 180L / 1000L))
                                .coerceAtMost(VAD_SILENCE_MAX_MS)
                            if (now - silenceStartedAt >= adaptiveSilence) {
                                break
                            }
                        } else {
                            silenceStartedAt = 0L
                        }
                        if (now - speechStartedAt > MAX_LISTEN_MS) {
                            break
                        }
                    }
                }
            } finally {
                try {
                    recorder.stop()
                } catch (_: Exception) {
                    // Ignore.
                }
                recorder.release()
            }

            val pcmBytes = pcmOut.toByteArray()
            val speechDurationMs = if (speechStartedAt > 0L) {
                System.currentTimeMillis() - speechStartedAt
            } else {
                0L
            }

            if (inSpeech && speechDurationMs >= VAD_MIN_MS && peakRms >= VAD_PEAK_MIN && pcmBytes.size > 3200) {
                val wavBytes = encodeWav(pcmBytes, SAMPLE_RATE)
                emitEvent(
                    mapOf(
                        "type" to "utterance_ready",
                        "wav" to wavBytes,
                        "durationMs" to speechDurationMs,
                        "peakRms" to peakRms
                    )
                )
            } else if (pcmBytes.size > 3200 && peakRms >= 0.03) {
                // Manual stop fallback if user tapped stop right after speaking.
                val wavBytes = encodeWav(pcmBytes, SAMPLE_RATE)
                emitEvent(
                    mapOf(
                        "type" to "utterance_ready",
                        "wav" to wavBytes,
                        "durationMs" to speechDurationMs,
                        "peakRms" to peakRms
                    )
                )
            } else {
                emitEvent(mapOf("type" to "no_speech"))
            }
            capturing = false
        }
    }

    private fun stopCapture() {
        capturing = false
        captureThread = null
    }

    private fun emitEvent(map: Map<String, Any?>) {
        val sink = eventSink ?: return
        mainHandler.post { sink.success(map) }
    }

    private fun encodeWav(pcm: ByteArray, sampleRate: Int): ByteArray {
        val totalDataLen = pcm.size + 36
        val byteRate = sampleRate * 2
        val header = ByteBuffer.allocate(44).order(ByteOrder.LITTLE_ENDIAN)
        header.put("RIFF".toByteArray(Charsets.US_ASCII))
        header.putInt(totalDataLen)
        header.put("WAVE".toByteArray(Charsets.US_ASCII))
        header.put("fmt ".toByteArray(Charsets.US_ASCII))
        header.putInt(16) // PCM chunk size
        header.putShort(1) // PCM format
        header.putShort(1) // Mono
        header.putInt(sampleRate)
        header.putInt(byteRate)
        header.putShort(2) // Block align
        header.putShort(16) // Bits per sample
        header.put("data".toByteArray(Charsets.US_ASCII))
        header.putInt(pcm.size)

        val out = ByteArrayOutputStream(44 + pcm.size)
        out.write(header.array())
        out.write(pcm)
        return out.toByteArray()
    }
}
