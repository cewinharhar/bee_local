/**
 * Bee Service Kotlin Client
 *
 * Native Android client using Kotlin coroutines.
 *
 * Usage:
 *   val client = BeeServiceClient("http://192.168.1.100:8000")
 *   val status = client.device.status()
 *
 * Dependencies:
 *   implementation("io.ktor:ktor-client-core:2.3.7")
 *   implementation("io.ktor:ktor-client-okhttp:2.3.7")
 *   implementation("io.ktor:ktor-client-content-negotiation:2.3.7")
 *   implementation("io.ktor:ktor-serialization-kotlinx-json:2.3.7")
 */

package com.bee.service.client

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.Json
import java.net.HttpURLConnection
import java.net.URL

// =============================================================================
// Models
// =============================================================================

@Serializable
data class DeviceStatus(
    val connected: Boolean,
    val address: String? = null,
    @SerialName("battery_level") val batteryLevel: Int? = null,
    val charging: Boolean? = null,
    val state: String? = null
)

@Serializable
data class DeviceInfo(
    val connected: Boolean,
    val address: String? = null,
    @SerialName("device_id") val deviceId: String? = null,
    val firmware: FirmwareInfo? = null,
    val battery: BatteryInfo? = null,
    val status: StatusInfo? = null,
    val bitrate: Int? = null
)

@Serializable
data class FirmwareInfo(
    val major: Int,
    val minor: Int,
    val patch: Int
)

@Serializable
data class BatteryInfo(
    val level: Int,
    val charging: Boolean
)

@Serializable
data class StatusInfo(
    val state: String,
    val codec: String
)

@Serializable
data class Recording(
    val id: String,
    @SerialName("created_at") val createdAt: String,
    @SerialName("duration_seconds") val durationSeconds: Double? = null,
    val codec: String,
    @SerialName("file_size_bytes") val fileSizeBytes: Int,
    val status: String,
    val title: String? = null,
    val notes: String? = null
)

@Serializable
data class RecordingsResponse(
    val data: List<Recording>,
    val count: Int
)

@Serializable
data class Transcript(
    val id: String,
    @SerialName("recording_id") val recordingId: String,
    @SerialName("created_at") val createdAt: String,
    val text: String,
    val segments: List<TranscriptSegment>,
    val language: String,
    val model: String,
    val status: String
)

@Serializable
data class TranscriptSegment(
    val start: Double,
    val end: Double,
    val text: String,
    val confidence: Double? = null
)

@Serializable
data class LLMProvider(
    val name: String,
    val type: String,
    val available: Boolean,
    val active: Boolean
)

@Serializable
data class LLMResponse(
    val content: String,
    val model: String,
    val provider: String,
    val usage: Map<String, Int> = emptyMap()
)

@Serializable
data class Message(
    val role: String,
    val content: String
)

@Serializable
data class ProviderConfig(
    val type: String,
    val name: String,
    @SerialName("base_url") val baseUrl: String? = null,
    @SerialName("api_key") val apiKey: String? = null,
    val model: String? = null,
    @SerialName("device_name") val deviceName: String? = null,
    @SerialName("set_active") val setActive: Boolean = false
)

// =============================================================================
// Client
// =============================================================================

class BeeServiceClient(private val baseUrl: String = "http://localhost:8000") {

    private val json = Json { ignoreUnknownKeys = true }

    // HTTP Helpers
    private inline fun <reified T> request(
        method: String,
        path: String,
        body: String? = null
    ): T {
        val url = URL("$baseUrl/api/v1$path")
        val connection = url.openConnection() as HttpURLConnection

        connection.requestMethod = method
        connection.setRequestProperty("Content-Type", "application/json")

        if (body != null) {
            connection.doOutput = true
            connection.outputStream.write(body.toByteArray())
        }

        val response = connection.inputStream.bufferedReader().readText()
        connection.disconnect()

        return json.decodeFromString(response)
    }

    private inline fun <reified T> get(path: String): T = request("GET", path)

    private inline fun <reified T> post(path: String, body: String? = null): T =
        request("POST", path, body)

    // ==========================================================================
    // Device API
    // ==========================================================================

    val device = object {
        fun status(): DeviceStatus = get("/device/status")

        fun info(): DeviceInfo = get("/device/info")

        fun scan(timeout: Double = 10.0): Map<String, Any> =
            get("/device/scan?timeout=$timeout")

        fun connect(address: String? = null): Map<String, Any> =
            post("/device/connect", """{"address": ${address?.let { "\"$it\"" } ?: "null"}}""")

        fun disconnect(): Map<String, Any> = post("/device/disconnect")

        fun mute(): Map<String, Any> = post("/device/mute")

        fun unmute(): Map<String, Any> = post("/device/unmute")

        fun powerOff(): Map<String, Any> = post("/device/power-off")
    }

    // ==========================================================================
    // Recordings API
    // ==========================================================================

    val recordings = object {
        fun list(skip: Int = 0, limit: Int = 100): RecordingsResponse =
            get("/recordings?skip=$skip&limit=$limit")

        fun get(id: String): Recording = get("/recordings/$id")

        fun audioUrl(id: String): String = "$baseUrl/api/v1/recordings/$id/audio"

        fun start(): Map<String, Any> = post("/recordings/start")

        fun stop(): Map<String, Any> = post("/recordings/stop")

        fun delete(id: String): Map<String, Any> =
            request("DELETE", "/recordings/$id")
    }

    // ==========================================================================
    // Transcripts API
    // ==========================================================================

    val transcripts = object {
        fun list(skip: Int = 0, limit: Int = 100): List<Transcript> =
            get("/transcripts?skip=$skip&limit=$limit")

        fun get(id: String): Transcript = get("/transcripts/$id")

        fun create(recordingId: String, language: String? = null): Transcript =
            post(
                "/transcripts",
                """{"recording_id": "$recordingId"${language?.let { ", \"language\": \"$it\"" } ?: ""}}"""
            )

        fun forRecording(recordingId: String): List<Transcript> =
            get("/transcripts/recording/$recordingId")
    }

    // ==========================================================================
    // LLM API
    // ==========================================================================

    val llm = object {
        fun providers(): List<LLMProvider> = get("/llm/providers")

        fun addProvider(config: ProviderConfig): Map<String, Any> =
            post("/llm/providers", json.encodeToString(ProviderConfig.serializer(), config))

        fun activate(name: String): Map<String, Any> =
            post("/llm/providers/$name/activate")

        fun summarize(text: String, temperature: Double = 0.7): LLMResponse =
            post("/llm/summarize", """{"text": "$text", "temperature": $temperature}""")

        fun insights(text: String, temperature: Double = 0.7): LLMResponse =
            post("/llm/insights", """{"text": "$text", "temperature": $temperature}""")

        fun todos(text: String, temperature: Double = 0.7): LLMResponse =
            post("/llm/todos", """{"text": "$text", "temperature": $temperature}""")

        fun generate(messages: List<Message>, temperature: Double = 0.7): LLMResponse =
            post(
                "/llm/generate",
                """{"messages": ${json.encodeToString(messages)}, "temperature": $temperature}"""
            )
    }
}
