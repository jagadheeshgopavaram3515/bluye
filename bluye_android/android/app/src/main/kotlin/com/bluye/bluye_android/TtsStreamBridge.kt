package com.bluye.bluye_android

import android.content.Context
import android.media.AudioAttributes
import android.media.AudioDeviceInfo
import android.media.AudioFocusRequest
import android.media.AudioFormat
import android.media.AudioManager
import android.media.AudioTrack
import android.media.MediaCodec
import android.media.MediaFormat
import android.os.Handler
import android.os.Looper
import android.os.Process
import io.flutter.plugin.common.EventChannel
import io.flutter.plugin.common.MethodCall
import io.flutter.plugin.common.MethodChannel
import java.io.ByteArrayOutputStream
import java.util.concurrent.LinkedBlockingQueue
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicInteger
import kotlin.concurrent.thread
import kotlin.math.max

/**
 * Progressive Edge-TTS MP3 frame decoder & AudioTrack streamer.
 *
 * Accepts raw MPEG audio chunks over `bluye/tts_stream` as they arrive from
 * Microsoft Edge ReadAloud WebSocket, slices complete MPEG-1/2 Layer III frames,
 * decodes via Android `MediaCodec("audio/mpeg")`, and writes PCM16 directly to
 * `AudioTrack` (`USAGE_ASSISTANT` / `CONTENT_TYPE_SPEECH`) without waiting for
 * `Path:turn.end` or touching disk temp files.
 */
class TtsStreamBridge(context: Context) :
    MethodChannel.MethodCallHandler,
    EventChannel.StreamHandler {

    companion object {
        const val METHOD_CHANNEL = "bluye/tts_stream"
        const val EVENT_CHANNEL = "bluye/tts_stream_events"
        private const val PREBUFFER_BYTES = 720 // ~1 Edge chunk (~120 ms @ 48 kbps, 5 MP3 frames)
        private const val QUEUE_CAPACITY = 256
    }

    private val appContext: Context = context.applicationContext
    private val audioManager =
        appContext.getSystemService(Context.AUDIO_SERVICE) as AudioManager
    private val mainHandler = Handler(Looper.getMainLooper())
    private val activeStreamId = AtomicInteger(0)

    private var eventSink: EventChannel.EventSink? = null

    @Volatile
    private var chunkQueue: LinkedBlockingQueue<ByteArray>? = null

    @Volatile
    private var workerThread: Thread? = null

    override fun onMethodCall(call: MethodCall, result: MethodChannel.Result) {
        when (call.method) {
            "startStream" -> {
                val streamId = (call.argument<Number>("streamId")?.toInt())
                    ?: activeStreamId.incrementAndGet()
                val prebufferBytes =
                    (call.argument<Number>("prebufferBytes")?.toInt()) ?: PREBUFFER_BYTES
                startStream(streamId, prebufferBytes)
                result.success(true)
            }

            "feedChunk" -> {
                val streamId = call.argument<Number>("streamId")?.toInt() ?: -1
                val data = call.argument<ByteArray>("chunk")
                if (data == null || data.isEmpty() || streamId != activeStreamId.get()) {
                    result.success(false)
                    return
                }
                val q = chunkQueue
                val accepted = q?.offer(data) ?: false
                result.success(accepted)
            }

            "finishStream" -> {
                val streamId = call.argument<Number>("streamId")?.toInt() ?: -1
                if (streamId == activeStreamId.get()) {
                    chunkQueue?.offer(ByteArray(0)) // EOS sentinel
                }
                result.success(true)
            }

            "stopStream" -> {
                val streamId = call.argument<Number>("streamId")?.toInt()
                if (streamId == null || streamId == activeStreamId.get()) {
                    stopCurrentStream()
                }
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
    }

    fun dispose() {
        stopCurrentStream()
        eventSink = null
    }

    private fun stopCurrentStream() {
        activeStreamId.incrementAndGet()
        val oldQueue = chunkQueue
        chunkQueue = null
        oldQueue?.clear()
        oldQueue?.offer(ByteArray(0))
        workerThread?.interrupt()
        workerThread = null
    }

    private fun startStream(streamId: Int, prebufferBytes: Int) {
        stopCurrentStream()
        activeStreamId.set(streamId)
        val queue = LinkedBlockingQueue<ByteArray>(QUEUE_CAPACITY)
        chunkQueue = queue
        workerThread = thread(start = true, name = "BluyeTtsStream-$streamId") {
            Process.setThreadPriority(Process.THREAD_PRIORITY_AUDIO)
            runStreamLoop(streamId, queue, prebufferBytes.coerceIn(288, 8192))
        }
    }

    private data class MpegHeader(
        val sampleRate: Int,
        val channels: Int,
        val frameLength: Int,
    )

    private fun parseMpegHeader(bytes: ByteArray, offset: Int): MpegHeader? {
        if (offset + 4 > bytes.size) return null
        val b0 = bytes[offset].toInt() and 0xFF
        val b1 = bytes[offset + 1].toInt() and 0xFF
        val b2 = bytes[offset + 2].toInt() and 0xFF
        val b3 = bytes[offset + 3].toInt() and 0xFF

        if (b0 != 0xFF || (b1 and 0xE0) != 0xE0) return null

        val versionId = (b1 ushr 3) and 0x03 // 0=2.5, 1=reserved, 2=2, 3=1
        val layer = (b1 ushr 1) and 0x03     // 1=Layer III
        val bitrateIdx = (b2 ushr 4) and 0x0F
        val sampleIdx = (b2 ushr 2) and 0x03
        val padding = (b2 ushr 1) and 0x01
        val channelMode = (b3 ushr 6) and 0x03

        if (versionId == 1 || layer != 1 || bitrateIdx == 0 || bitrateIdx == 15 || sampleIdx == 3) {
            return null
        }

        val sampleRate = when (versionId) {
            3 -> intArrayOf(44100, 48000, 32000)[sampleIdx]
            2 -> intArrayOf(22050, 24000, 16000)[sampleIdx]
            else -> intArrayOf(11025, 12000, 8000)[sampleIdx]
        }

        val bitrateKbps = if (versionId == 3) {
            intArrayOf(0, 32, 40, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320, 0)[bitrateIdx]
        } else {
            intArrayOf(0, 8, 16, 24, 32, 40, 48, 56, 64, 80, 96, 112, 128, 144, 160, 0)[bitrateIdx]
        }
        if (bitrateKbps <= 0) return null

        val coeff = if (versionId == 3) 144000 else 72000
        val frameLength = (coeff * bitrateKbps) / sampleRate + padding
        if (frameLength < 4 || frameLength > 4096) return null
        val channels = if (channelMode == 3) 1 else 2
        return MpegHeader(sampleRate = sampleRate, channels = channels, frameLength = frameLength)
    }

    private fun runStreamLoop(
        streamId: Int,
        queue: LinkedBlockingQueue<ByteArray>,
        prebufferBytes: Int,
    ) {
        val pending = ByteArrayOutputStream(8192)
        var eos = false
        var codec: MediaCodec? = null
        var audioTrack: AudioTrack? = null
        var focusRequest: AudioFocusRequest? = null
        var firstAudibleSent = false
        var startMs = System.currentTimeMillis()
        var currentSampleRate = 0
        var currentChannels = 0
        var completedNormally = false
        var totalPcmFramesWritten = 0L

        fun isAlive() = streamId == activeStreamId.get() && !Thread.currentThread().isInterrupted

        fun ensureAudioTrack(sampleRate: Int, channels: Int): AudioTrack {
            if (audioTrack != null && currentSampleRate == sampleRate && currentChannels == channels) {
                return audioTrack!!
            }
            try {
                audioTrack?.stop()
                audioTrack?.release()
            } catch (_: Exception) {
            }
            totalPcmFramesWritten = 0L
            val channelMask =
                if (channels == 1) AudioFormat.CHANNEL_OUT_MONO else AudioFormat.CHANNEL_OUT_STEREO
            val minBuf = AudioTrack.getMinBufferSize(
                sampleRate,
                channelMask,
                AudioFormat.ENCODING_PCM_16BIT,
            ).coerceAtLeast(2048)
            val attrs = AudioAttributes.Builder()
                .setUsage(AudioAttributes.USAGE_ASSISTANT)
                .setContentType(AudioAttributes.CONTENT_TYPE_SPEECH)
                .build()
            val format = AudioFormat.Builder()
                .setSampleRate(sampleRate)
                .setChannelMask(channelMask)
                .setEncoding(AudioFormat.ENCODING_PCM_16BIT)
                .build()
            if (focusRequest == null) {
                focusRequest = AudioFocusRequest.Builder(AudioManager.AUDIOFOCUS_GAIN_TRANSIENT)
                    .setAudioAttributes(attrs)
                    .build()
                audioManager.requestAudioFocus(focusRequest!!)
            }
            val track = AudioTrack.Builder()
                .setAudioAttributes(attrs)
                .setAudioFormat(format)
                .setTransferMode(AudioTrack.MODE_STREAM)
                .setBufferSizeInBytes(max(minBuf * 2, 4096))
                .build()
            track.play()
            currentSampleRate = sampleRate
            currentChannels = channels
            audioTrack = track
            return track
        }

        fun drainCodecOutput(mc: MediaCodec, bufferInfo: MediaCodec.BufferInfo, timeoutUs: Long): Boolean {
            while (isAlive()) {
                val outIdx = mc.dequeueOutputBuffer(bufferInfo, timeoutUs)
                if (outIdx == MediaCodec.INFO_TRY_AGAIN_LATER) {
                    return false
                }
                if (outIdx == MediaCodec.INFO_OUTPUT_FORMAT_CHANGED) {
                    val outFmt = mc.outputFormat
                    val sr = outFmt.getInteger(MediaFormat.KEY_SAMPLE_RATE)
                    val ch = outFmt.getInteger(MediaFormat.KEY_CHANNEL_COUNT)
                    ensureAudioTrack(sr, ch)
                    continue
                }
                if (outIdx >= 0) {
                    val outBuf = mc.getOutputBuffer(outIdx)
                    if (outBuf != null && bufferInfo.size > 0 && isAlive()) {
                        val pcm = ByteArray(bufferInfo.size)
                        outBuf.position(bufferInfo.offset)
                        outBuf.get(pcm)
                        val track = ensureAudioTrack(currentSampleRate, currentChannels)
                        val bytesPerFrame = (currentChannels.coerceAtLeast(1) * 2)
                        var written = 0
                        while (written < pcm.size && isAlive()) {
                            val n = track.write(pcm, written, pcm.size - written)
                            if (n <= 0) break
                            written += n
                            totalPcmFramesWritten += (n / bytesPerFrame).toLong()
                            if (!firstAudibleSent && n > 0) {
                                firstAudibleSent = true
                                emitEvent(
                                    mapOf(
                                        "type" to "first_audible",
                                        "streamId" to streamId,
                                        "decodeSetupMs" to (System.currentTimeMillis() - startMs),
                                    )
                                )
                            }
                        }
                    }
                    val endReached = (bufferInfo.flags and MediaCodec.BUFFER_FLAG_END_OF_STREAM) != 0
                    mc.releaseOutputBuffer(outIdx, false)
                    if (endReached) return true
                }
            }
            return true
        }

        try {
            // Step 1: Accumulate safe initial prebuffer (2 chunks ~240ms) or EOS for tiny words.
            while (isAlive() && !eos && pending.size() < prebufferBytes) {
                val chunk = queue.poll(50, TimeUnit.MILLISECONDS) ?: continue
                if (chunk.isEmpty()) {
                    eos = true
                } else {
                    pending.write(chunk)
                }
            }
            if (!isAlive() || pending.size() == 0) return

            startMs = System.currentTimeMillis()
            val bufferInfo = MediaCodec.BufferInfo()
            var inputEosQueued = false
            var accum = pending.toByteArray()
            pending.reset()
            var pos = 0

            // Locate first MPEG sync header.
            while (pos + 4 <= accum.size && parseMpegHeader(accum, pos) == null) {
                pos++
            }
            val firstHeader = if (pos + 4 <= accum.size) parseMpegHeader(accum, pos) else null
            if (firstHeader == null) {
                emitEvent(
                    mapOf(
                        "type" to "stream_error",
                        "streamId" to streamId,
                        "message" to "No valid MPEG frame header in initial TTS buffer",
                    )
                )
                return
            }

            ensureAudioTrack(firstHeader.sampleRate, firstHeader.channels)
            val format = MediaFormat.createAudioFormat(
                MediaFormat.MIMETYPE_AUDIO_MPEG,
                firstHeader.sampleRate,
                firstHeader.channels,
            )
            val mc = MediaCodec.createDecoderByType(MediaFormat.MIMETYPE_AUDIO_MPEG)
            mc.configure(format, null, null, 0)
            mc.start()
            codec = mc

            // Step 2: Producer-consumer frame slice -> decode -> AudioTrack loop.
            while (isAlive()) {
                // Non-blocking drain of newly arrived chunks so queue keeps flowing.
                while (!eos) {
                    val nextChunk = queue.poll() ?: break
                    if (nextChunk.isEmpty()) {
                        eos = true
                    } else {
                        val rem = accum.size - pos
                        val merged = ByteArray(rem + nextChunk.size)
                        if (rem > 0) System.arraycopy(accum, pos, merged, 0, rem)
                        System.arraycopy(nextChunk, 0, merged, rem, nextChunk.size)
                        accum = merged
                        pos = 0
                    }
                }

                // If we don't have a complete frame yet and not EOS, wait briefly for next chunk.
                var header = parseMpegHeader(accum, pos)
                while (header == null && pos + 4 <= accum.size) {
                    pos++
                    header = parseMpegHeader(accum, pos)
                }

                if ((header == null || pos + header.frameLength > accum.size) && !eos) {
                    // Wait up to 40 ms for more audio from WebSocket while draining decoder output.
                    drainCodecOutput(mc, bufferInfo, 0L)
                    val waited = queue.poll(40, TimeUnit.MILLISECONDS)
                    if (waited != null) {
                        if (waited.isEmpty()) {
                            eos = true
                        } else {
                            val rem = accum.size - pos
                            val merged = ByteArray(rem + waited.size)
                            if (rem > 0) System.arraycopy(accum, pos, merged, 0, rem)
                            System.arraycopy(waited, 0, merged, rem, waited.size)
                            accum = merged
                            pos = 0
                        }
                    }
                    continue
                }

                if (header != null && pos + header.frameLength <= accum.size) {
                    val inIdx = mc.dequeueInputBuffer(10000L)
                    if (inIdx >= 0) {
                        val inBuf = mc.getInputBuffer(inIdx)
                        if (inBuf != null) {
                            inBuf.clear()
                            inBuf.put(accum, pos, header.frameLength)
                            mc.queueInputBuffer(inIdx, 0, header.frameLength, 0L, 0)
                            pos += header.frameLength
                        }
                    }
                } else if (eos && !inputEosQueued) {
                    val inIdx = mc.dequeueInputBuffer(10000L)
                    if (inIdx >= 0) {
                        mc.queueInputBuffer(inIdx, 0, 0, 0L, MediaCodec.BUFFER_FLAG_END_OF_STREAM)
                        inputEosQueued = true
                    }
                }

                val codecDone = drainCodecOutput(mc, bufferInfo, if (inputEosQueued) 10000L else 0L)
                if (inputEosQueued && codecDone) {
                    completedNormally = true
                    break
                }
            }

            if (completedNormally && isAlive()) {
                val track = audioTrack
                if (track != null && currentSampleRate > 0) {
                    try {
                        // Pad 60 ms of zero PCM so AudioFlinger/codec/BT flushes the
                        // entire final syllable instead of truncating at track.stop().
                        val ch = currentChannels.coerceAtLeast(1)
                        val tailFrames = (currentSampleRate * 60) / 1000
                        val bytesPerFrame = ch * 2
                        val silence = ByteArray(tailFrames * bytesPerFrame)
                        var sw = 0
                        while (sw < silence.size && isAlive()) {
                            val n = track.write(silence, sw, silence.size - sw)
                            if (n <= 0) break
                            sw += n
                            totalPcmFramesWritten += (n / bytesPerFrame).toLong()
                        }

                        track.stop()

                        // Drain until AudioTrack's playback head reaches the written frame count.
                        val headStart = track.playbackHeadPosition.toLong() and 0xFFFFFFFFL
                        val remainingFrames = (totalPcmFramesWritten - headStart).coerceAtLeast(0L)
                        val maxWaitMs = ((remainingFrames * 1000L) / currentSampleRate) + 600L
                        val drainDeadline = System.currentTimeMillis() + maxWaitMs
                        var lastHead = headStart
                        var lastAdvanceAt = System.currentTimeMillis()
                        while (isAlive() && System.currentTimeMillis() < drainDeadline) {
                            val head = track.playbackHeadPosition.toLong() and 0xFFFFFFFFL
                            if (head >= totalPcmFramesWritten) break
                            if (head > lastHead) {
                                lastHead = head
                                lastAdvanceAt = System.currentTimeMillis()
                            } else if (System.currentTimeMillis() - lastAdvanceAt > 350L) {
                                break
                            }
                            Thread.sleep(25)
                        }

                        // Extra HAL/Bluetooth sink settle margin after AudioTrack head catches up.
                        val btActive = audioManager
                            .getDevices(AudioManager.GET_DEVICES_OUTPUTS)
                            .any {
                                it.type == AudioDeviceInfo.TYPE_BLUETOOTH_A2DP ||
                                    it.type == AudioDeviceInfo.TYPE_BLUETOOTH_SCO ||
                                    it.type == AudioDeviceInfo.TYPE_BLE_HEADSET
                            }
                        val tailMarginMs = if (btActive) 180L else 90L
                        if (isAlive()) Thread.sleep(tailMarginMs)
                    } catch (_: Exception) {
                    }
                }
                if (isAlive()) {
                    emitEvent(
                        mapOf(
                            "type" to "playback_complete",
                            "streamId" to streamId,
                        )
                    )
                }
            }
        } catch (_: InterruptedException) {
            // Cancelled via stopStream().
        } catch (e: Exception) {
            emitEvent(
                mapOf(
                    "type" to "stream_error",
                    "streamId" to streamId,
                    "message" to (e.message ?: e.toString()),
                )
            )
        } finally {
            try {
                codec?.stop()
            } catch (_: Exception) {
            }
            try {
                codec?.release()
            } catch (_: Exception) {
            }
            try {
                if (!completedNormally || !isAlive()) {
                    audioTrack?.pause()
                    audioTrack?.flush()
                }
                audioTrack?.release()
            } catch (_: Exception) {
            }
            focusRequest?.let {
                try {
                    audioManager.abandonAudioFocusRequest(it)
                } catch (_: Exception) {
                }
            }
        }
    }

    private fun emitEvent(payload: Map<String, Any?>) {
        val sink = eventSink ?: return
        mainHandler.post { sink.success(payload) }
    }
}
