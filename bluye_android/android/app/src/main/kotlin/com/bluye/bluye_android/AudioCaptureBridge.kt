package com.bluye.bluye_android

import android.Manifest
import android.app.Activity
import android.content.Context
import android.content.pm.PackageManager
import android.media.AudioFormat
import android.media.AudioRecord
import android.media.MediaRecorder
import android.media.audiofx.AcousticEchoCanceler
import android.media.audiofx.AutomaticGainControl
import android.media.audiofx.NoiseSuppressor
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
import kotlin.math.abs
import kotlin.math.max
import kotlin.math.min
import kotlin.math.sqrt

/**
 * Continuous 16 kHz mono PCM16 microphone capture with:
 * - Android NoiseSuppressor + AutomaticGainControl + AcousticEchoCanceler
 * - 120 Hz 1st-order High-Pass IIR filter on VAD energy (attenuates motorcycle engine & wind rumble)
 * - Adaptive ambient noise floor tracking + onset frame confirmation + ZCR wind/hum rejection
 * - Pause/resume gating during TTS/feeding playback to prevent self-echo
 */
class AudioCaptureBridge(private val activity: Activity) :
    MethodChannel.MethodCallHandler,
    EventChannel.StreamHandler {

    companion object {
        const val METHOD_CHANNEL = "bluye/audio_capture"
        const val EVENT_CHANNEL = "bluye/audio_events"
        private const val REQUEST_CODE_AUDIO = 4201
        private const val SAMPLE_RATE = 16000
        private const val FRAME_SAMPLES = 480 // 30 ms @ 16 kHz

        // 1st-order High-Pass Filter (~120 Hz cutoff at 16 kHz)
        private const val HPF_ALPHA = 0.954

        // Calibrated base thresholds + adaptive ambient noise multipliers
        private const val VAD_START_RMS_MIN = 0.024
        private const val VAD_STOP_RMS_MIN = 0.013
        private const val VAD_PEAK_MIN = 0.045
        private const val NOISE_FLOOR_INIT = 0.008
        private const val HEAVY_TRAFFIC_FLOOR = 0.014
        private const val START_NOISE_MULT = 2.5
        private const val TRAFFIC_START_NOISE_MULT = 2.85
        private const val STOP_NOISE_MULT = 1.65
        private const val PEAK_NOISE_MULT = 3.0
        private const val TRAFFIC_PEAK_NOISE_MULT = 3.4
        private const val ONSET_FRAMES_REQUIRED = 4 // ~120 ms continuous onset
        private const val TRAFFIC_ONSET_FRAMES_REQUIRED = 6 // ~180 ms in heavy traffic
        private const val MIN_VOICED_FRAMES = 7 // ~210 ms voiced frames in utterance
        private const val MIN_VOICED_ZCR = 0.018
        private const val MAX_WIND_ZCR = 0.45
        private const val VAD_MIN_MS = 320L
        private const val VAD_SILENCE_MS = 650L
        private const val VAD_SILENCE_MAX_MS = 2400L
        private const val MAX_UTTERANCE_MS = 40000L
    }

    private val appContext: Context = activity.applicationContext
    private val mainHandler = Handler(Looper.getMainLooper())

    private var eventSink: EventChannel.EventSink? = null
    private var pendingPermResult: MethodChannel.Result? = null

    @Volatile
    private var sessionActive = false

    @Volatile
    private var vadPaused = false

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
                vadPaused = false
                startContinuousSession()
                result.success(true)
            }
            "stopListening" -> {
                stopCapture()
                result.success(true)
            }
            "setPaused" -> {
                val paused = call.argument<Boolean>("paused") == true
                vadPaused = paused
                emitEvent(
                    mapOf(
                        "type" to "vad_state",
                        "vadState" to if (paused) "PAUSED_TTS" else if (sessionActive) "LISTENING" else "IDLE"
                    )
                )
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

    private fun startContinuousSession() {
        if (sessionActive && captureThread?.isAlive == true) {
            emitEvent(mapOf("type" to "listening_started", "audioRecordState" to "RECORDING"))
            return
        }
        sessionActive = true
        captureThread = thread(start = true, name = "BluyeContinuousVAD") {
            val minBuf = AudioRecord.getMinBufferSize(
                SAMPLE_RATE,
                AudioFormat.CHANNEL_IN_MONO,
                AudioFormat.ENCODING_PCM_16BIT
            ).coerceAtLeast(3200)

            var audioSourceName = "VOICE_COMMUNICATION"
            var recorder = createRecorder(MediaRecorder.AudioSource.VOICE_COMMUNICATION, minBuf * 2)
            if (recorder == null) {
                audioSourceName = "MIC"
                recorder = createRecorder(MediaRecorder.AudioSource.MIC, minBuf * 2)
            }
            if (recorder == null) {
                emitEvent(
                    mapOf(
                        "type" to "error",
                        "message" to "Failed to initialize AudioRecord",
                        "audioRecordState" to "UNINITIALIZED"
                    )
                )
                sessionActive = false
                return@thread
            }

            var agc: AutomaticGainControl? = null
            var aec: AcousticEchoCanceler? = null
            var ns: NoiseSuppressor? = null
            try {
                if (NoiseSuppressor.isAvailable()) {
                    ns = NoiseSuppressor.create(recorder.audioSessionId)?.apply {
                        enabled = true
                    }
                }
                if (AutomaticGainControl.isAvailable()) {
                    agc = AutomaticGainControl.create(recorder.audioSessionId)?.apply {
                        enabled = true
                    }
                }
                if (AcousticEchoCanceler.isAvailable()) {
                    aec = AcousticEchoCanceler.create(recorder.audioSessionId)?.apply {
                        enabled = true
                    }
                }
            } catch (_: Exception) {
                // AudioEffect optional across OEMs.
            }

            val shortBuf = ShortArray(FRAME_SAMPLES)
            var pcmOut = ByteArrayOutputStream()
            val preRoll = ArrayDeque<ByteArray>()
            var inSpeech = false
            var onsetCount = 0
            var voicedFrames = 0
            var speechFrames = 0
            var zcrSum = 0.0
            var zcrDiffSum = 0.0
            var prevSegZcr = 0.0
            var rmsSum = 0.0
            var rmsDiffSum = 0.0
            var prevSegRms = 0.0
            var speechStartedAt = 0L
            var silenceStartedAt = 0L
            var peakRms = 0.0
            var noiseFloor = NOISE_FLOOR_INIT
            var hpfPrevIn = 0.0
            var hpfPrevOut = 0.0
            var lastMeterAt = 0L
            var capturedSegments = 0
            var acceptedSegments = 0
            var rejectedSegments = 0

            try {
                recorder.startRecording()
                val fxLabel = buildString {
                    append("RECORDING ($audioSourceName")
                    if (ns?.enabled == true) append("+NS")
                    if (agc?.enabled == true) append("+AGC")
                    if (aec?.enabled == true) append("+AEC")
                    append(")")
                }
                emitEvent(
                    mapOf(
                        "type" to "listening_started",
                        "audioRecordState" to fxLabel,
                        "vadState" to "LISTENING"
                    )
                )

                while (sessionActive) {
                    val read = recorder.read(shortBuf, 0, FRAME_SAMPLES)
                    if (read <= 0) continue

                    val now = System.currentTimeMillis()
                    if (vadPaused) {
                        if (inSpeech) {
                            inSpeech = false
                            onsetCount = 0
                            voicedFrames = 0
                            speechFrames = 0
                            zcrSum = 0.0
                            zcrDiffSum = 0.0
                            prevSegZcr = 0.0
                            rmsSum = 0.0
                            rmsDiffSum = 0.0
                            prevSegRms = 0.0
                            pcmOut.reset()
                            preRoll.clear()
                            peakRms = 0.0
                            silenceStartedAt = 0L
                        }
                        if (now - lastMeterAt >= 250L) {
                            lastMeterAt = now
                            emitEvent(
                                mapOf(
                                    "type" to "audio_level",
                                    "rms" to 0.0,
                                    "peakRms" to 0.0,
                                    "noiseFloorRms" to noiseFloor,
                                    "vadState" to "PAUSED_TTS"
                                )
                            )
                        }
                        continue
                    }

                    // 120 Hz HPF energy + ZCR computed off UI thread for motorcycle/wind noise rejection.
                    var hpfSumSq = 0.0
                    var zeroCrossings = 0
                    var prevSign = false
                    for (i in 0 until read) {
                        val x = shortBuf[i] / 32768.0
                        val y = HPF_ALPHA * (hpfPrevOut + x - hpfPrevIn)
                        hpfPrevIn = x
                        hpfPrevOut = y
                        hpfSumSq += y * y
                        val sign = y >= 0.0
                        if (i > 0 && sign != prevSign) zeroCrossings++
                        prevSign = sign
                    }
                    val rms = sqrt(hpfSumSq / read)
                    val frameZcr = zeroCrossings.toDouble() / read
                    if (rms > peakRms) peakRms = rms

                    val startMult = if (noiseFloor >= HEAVY_TRAFFIC_FLOOR) {
                        TRAFFIC_START_NOISE_MULT
                    } else {
                        START_NOISE_MULT
                    }
                    val dynStart = min(0.20, max(VAD_START_RMS_MIN, noiseFloor * startMult))
                    val dynStop = min(0.12, max(VAD_STOP_RMS_MIN, noiseFloor * STOP_NOISE_MULT))
                    val requiredOnset = if (noiseFloor >= HEAVY_TRAFFIC_FLOOR) {
                        TRAFFIC_ONSET_FRAMES_REQUIRED
                    } else {
                        ONSET_FRAMES_REQUIRED
                    }

                    val bytes = ByteArray(read * 2)
                    ByteBuffer.wrap(bytes)
                        .order(ByteOrder.LITTLE_ENDIAN)
                        .asShortBuffer()
                        .put(shortBuf, 0, read)

                    if (now - lastMeterAt >= 220L) {
                        lastMeterAt = now
                        emitEvent(
                            mapOf(
                                "type" to "audio_level",
                                "rms" to rms,
                                "peakRms" to peakRms,
                                "noiseFloorRms" to noiseFloor,
                                "capturedSegments" to capturedSegments,
                                "acceptedSegments" to acceptedSegments,
                                "rejectedSegments" to rejectedSegments,
                                "vadState" to if (inSpeech) "SPEECH_ACTIVE" else "LISTENING"
                            )
                        )
                    }

                    if (!inSpeech) {
                        preRoll.addLast(bytes)
                        if (preRoll.size > 12) preRoll.removeFirst()

                        // Require plausible human speech ZCR + sustained onset frames above adaptive floor.
                        val speechLikeFrame = rms >= dynStart &&
                            frameZcr >= MIN_VOICED_ZCR &&
                            frameZcr <= MAX_WIND_ZCR
                        if (speechLikeFrame) {
                            onsetCount++
                            if (onsetCount >= requiredOnset) {
                                inSpeech = true
                                speechStartedAt = now - (requiredOnset * 30L)
                                silenceStartedAt = 0L
                                peakRms = rms
                                voicedFrames = onsetCount
                                speechFrames = onsetCount
                                zcrSum = frameZcr * onsetCount
                                zcrDiffSum = 0.0
                                prevSegZcr = frameZcr
                                rmsSum = rms * onsetCount
                                rmsDiffSum = 0.0
                                prevSegRms = rms
                                onsetCount = 0
                                pcmOut = ByteArrayOutputStream()
                                for (chunk in preRoll) {
                                    pcmOut.write(chunk)
                                }
                                preRoll.clear()
                                emitEvent(
                                    mapOf(
                                        "type" to "speech_start",
                                        "rms" to rms,
                                        "noiseFloorRms" to noiseFloor,
                                        "vadState" to "SPEECH_ACTIVE"
                                    )
                                )
                            }
                        } else {
                            onsetCount = 0
                            // Track ambient noise floor smoothly (slow upward adaptation prevents rapid spikes locking out speech).
                            val alpha = if (rms < noiseFloor) 0.08 else 0.025
                            noiseFloor = ((1.0 - alpha) * noiseFloor + alpha * rms)
                                .coerceIn(0.003, 0.065)
                        }
                    } else {
                        pcmOut.write(bytes)
                        speechFrames++
                        zcrSum += frameZcr
                        zcrDiffSum += abs(frameZcr - prevSegZcr)
                        prevSegZcr = frameZcr
                        rmsSum += rms
                        rmsDiffSum += abs(rms - prevSegRms)
                        prevSegRms = rms
                        var endUtterance = false
                        if (rms >= dynStop) {
                            if (frameZcr in MIN_VOICED_ZCR..MAX_WIND_ZCR) {
                                voicedFrames++
                            }
                            silenceStartedAt = 0L
                        } else {
                            if (silenceStartedAt == 0L) silenceStartedAt = now
                            val speechMs = now - speechStartedAt
                            val adaptiveSilence = (VAD_SILENCE_MS +
                                ((speechMs - 2000L).coerceAtLeast(0L) * 250L / 1000L))
                                .coerceAtMost(VAD_SILENCE_MAX_MS)
                            if (now - silenceStartedAt >= adaptiveSilence) {
                                endUtterance = true
                            }
                        }
                        if (now - speechStartedAt >= MAX_UTTERANCE_MS) {
                            endUtterance = true
                        }

                        if (endUtterance) {
                            capturedSegments++
                            val pcmBytes = pcmOut.toByteArray()
                            val speechDurationMs = now - speechStartedAt
                            val capturedPeak = peakRms
                            val avgZcr = if (speechFrames > 0) zcrSum / speechFrames else 0.0
                            val avgRms = if (speechFrames > 0) rmsSum / speechFrames else 0.0
                            val deltaCount = max(1, speechFrames - 1)
                            val modRatio = (rmsDiffSum / deltaCount) / max(avgRms, 1e-6)
                            val avgZcrDelta = zcrDiffSum / deltaCount
                            val voicedRatio = if (speechFrames > 0) voicedFrames.toDouble() / speechFrames else 0.0
                            val heavyTraffic = noiseFloor >= HEAVY_TRAFFIC_FLOOR
                            val peakMult = if (heavyTraffic) TRAFFIC_PEAK_NOISE_MULT else PEAK_NOISE_MULT
                            val requiredPeak = min(0.26, max(VAD_PEAK_MIN, noiseFloor * peakMult))
                            val isTrafficDrone = heavyTraffic && (
                                voicedRatio < 0.45 ||
                                    (modRatio < 0.055 && capturedPeak < noiseFloor * 4.5)
                            )
                            val isTonalHorn = speechFrames >= 10 &&
                                avgZcrDelta < 0.012 &&
                                modRatio < 0.065
                            val rejectReason = when {
                                speechDurationMs < VAD_MIN_MS -> "too_short"
                                pcmBytes.size <= 3200 -> "too_small"
                                capturedPeak < requiredPeak -> "low_peak_snr"
                                voicedFrames < MIN_VOICED_FRAMES -> "transient_noise"
                                avgZcr > MAX_WIND_ZCR -> "wind_noise"
                                avgZcr < MIN_VOICED_ZCR -> "engine_hum"
                                isTonalHorn -> "horn_tone"
                                isTrafficDrone -> "traffic_drone"
                                else -> null
                            }

                            inSpeech = false
                            onsetCount = 0
                            voicedFrames = 0
                            speechFrames = 0
                            zcrSum = 0.0
                            zcrDiffSum = 0.0
                            prevSegZcr = 0.0
                            rmsSum = 0.0
                            rmsDiffSum = 0.0
                            prevSegRms = 0.0
                            pcmOut.reset()
                            peakRms = 0.0
                            silenceStartedAt = 0L

                            if (rejectReason == null) {
                                acceptedSegments++
                                vadPaused = true
                                val wavBytes = encodeWav(pcmBytes, SAMPLE_RATE)
                                emitEvent(
                                    mapOf(
                                        "type" to "utterance_ready",
                                        "wav" to wavBytes,
                                        "durationMs" to speechDurationMs,
                                        "peakRms" to capturedPeak,
                                        "noiseFloorRms" to noiseFloor,
                                        "capturedSegments" to capturedSegments,
                                        "acceptedSegments" to acceptedSegments,
                                        "rejectedSegments" to rejectedSegments,
                                        "vadState" to "PROCESSING"
                                    )
                                )
                            } else {
                                rejectedSegments++
                                emitEvent(
                                    mapOf(
                                        "type" to "vad_state",
                                        "noiseFloorRms" to noiseFloor,
                                        "capturedSegments" to capturedSegments,
                                        "acceptedSegments" to acceptedSegments,
                                        "rejectedSegments" to rejectedSegments,
                                        "rejectReason" to rejectReason,
                                        "vadState" to "LISTENING"
                                    )
                                )
                            }
                        }
                    }
                }
            } finally {
                ns?.release()
                agc?.release()
                aec?.release()
                try {
                    recorder.stop()
                } catch (_: Exception) {
                    // Ignore.
                }
                recorder.release()
                emitEvent(
                    mapOf(
                        "type" to "vad_state",
                        "vadState" to "IDLE",
                        "audioRecordState" to "STOPPED"
                    )
                )
            }
        }
    }

    private fun createRecorder(source: Int, bufSize: Int): AudioRecord? {
        return try {
            val r = AudioRecord(
                source,
                SAMPLE_RATE,
                AudioFormat.CHANNEL_IN_MONO,
                AudioFormat.ENCODING_PCM_16BIT,
                bufSize
            )
            if (r.state == AudioRecord.STATE_INITIALIZED) r else {
                r.release()
                null
            }
        } catch (_: SecurityException) {
            null
        } catch (_: IllegalArgumentException) {
            null
        }
    }

    private fun stopCapture() {
        sessionActive = false
        vadPaused = false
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
        header.putInt(16)
        header.putShort(1)
        header.putShort(1)
        header.putInt(sampleRate)
        header.putInt(byteRate)
        header.putShort(2)
        header.putShort(16)
        header.put("data".toByteArray(Charsets.US_ASCII))
        header.putInt(pcm.size)

        val out = ByteArrayOutputStream(44 + pcm.size)
        out.write(header.array())
        out.write(pcm)
        return out.toByteArray()
    }
}
