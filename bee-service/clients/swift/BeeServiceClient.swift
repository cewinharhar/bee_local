/**
 * Bee Service Swift Client
 *
 * Native iOS client using async/await.
 *
 * Usage:
 *   let client = BeeServiceClient(baseURL: "http://192.168.1.100:8000")
 *   let status = try await client.device.status()
 */

import Foundation

// MARK: - Models

public struct DeviceStatus: Codable {
    public let connected: Bool
    public let address: String?
    public let batteryLevel: Int?
    public let charging: Bool?
    public let state: String?

    enum CodingKeys: String, CodingKey {
        case connected, address, state, charging
        case batteryLevel = "battery_level"
    }
}

public struct DeviceInfo: Codable {
    public let connected: Bool
    public let address: String?
    public let deviceId: String?
    public let firmware: FirmwareInfo?
    public let battery: BatteryInfo?
    public let status: StatusInfo?
    public let bitrate: Int?

    enum CodingKeys: String, CodingKey {
        case connected, address, firmware, battery, status, bitrate
        case deviceId = "device_id"
    }
}

public struct FirmwareInfo: Codable {
    public let major: Int
    public let minor: Int
    public let patch: Int
}

public struct BatteryInfo: Codable {
    public let level: Int
    public let charging: Bool
}

public struct StatusInfo: Codable {
    public let state: String
    public let codec: String
}

public struct Recording: Codable, Identifiable {
    public let id: String
    public let createdAt: String
    public let durationSeconds: Double?
    public let codec: String
    public let fileSizeBytes: Int
    public let status: String
    public let title: String?
    public let notes: String?

    enum CodingKeys: String, CodingKey {
        case id, codec, status, title, notes
        case createdAt = "created_at"
        case durationSeconds = "duration_seconds"
        case fileSizeBytes = "file_size_bytes"
    }
}

public struct Transcript: Codable, Identifiable {
    public let id: String
    public let recordingId: String
    public let createdAt: String
    public let text: String
    public let segments: [TranscriptSegment]
    public let language: String
    public let model: String
    public let status: String

    enum CodingKeys: String, CodingKey {
        case id, text, segments, language, model, status
        case recordingId = "recording_id"
        case createdAt = "created_at"
    }
}

public struct TranscriptSegment: Codable {
    public let start: Double
    public let end: Double
    public let text: String
    public let confidence: Double?
}

public struct LLMProvider: Codable {
    public let name: String
    public let type: String
    public let available: Bool
    public let active: Bool
}

public struct LLMResponse: Codable {
    public let content: String
    public let model: String
    public let provider: String
    public let usage: [String: Int]
}

public struct Message: Codable {
    public let role: String
    public let content: String

    public init(role: String, content: String) {
        self.role = role
        self.content = content
    }
}

// MARK: - Errors

public enum BeeServiceError: Error {
    case invalidURL
    case networkError(Error)
    case httpError(Int, String)
    case decodingError(Error)
}

// MARK: - Client

public class BeeServiceClient {
    private let baseURL: String
    private let session: URLSession

    public init(baseURL: String = "http://localhost:8000") {
        self.baseURL = baseURL.trimmingCharacters(in: CharacterSet(charactersIn: "/"))
        self.session = URLSession.shared
    }

    // MARK: - HTTP Helpers

    private func request<T: Decodable>(
        method: String,
        path: String,
        body: Encodable? = nil
    ) async throws -> T {
        guard let url = URL(string: "\(baseURL)/api/v1\(path)") else {
            throw BeeServiceError.invalidURL
        }

        var request = URLRequest(url: url)
        request.httpMethod = method
        request.setValue("application/json", forHTTPHeaderField: "Content-Type")

        if let body = body {
            request.httpBody = try JSONEncoder().encode(body)
        }

        let (data, response) = try await session.data(for: request)

        guard let httpResponse = response as? HTTPURLResponse else {
            throw BeeServiceError.networkError(NSError(domain: "Invalid response", code: 0))
        }

        guard (200...299).contains(httpResponse.statusCode) else {
            let message = String(data: data, encoding: .utf8) ?? "Unknown error"
            throw BeeServiceError.httpError(httpResponse.statusCode, message)
        }

        do {
            let decoder = JSONDecoder()
            return try decoder.decode(T.self, from: data)
        } catch {
            throw BeeServiceError.decodingError(error)
        }
    }

    // MARK: - Device API

    public var device: DeviceAPI { DeviceAPI(client: self) }

    public class DeviceAPI {
        private let client: BeeServiceClient

        init(client: BeeServiceClient) { self.client = client }

        public func status() async throws -> DeviceStatus {
            try await client.request(method: "GET", path: "/device/status")
        }

        public func info() async throws -> DeviceInfo {
            try await client.request(method: "GET", path: "/device/info")
        }

        public func scan(timeout: Double = 10) async throws -> [String: Any] {
            try await client.request(method: "POST", path: "/device/scan?timeout=\(timeout)")
        }

        public func connect(address: String? = nil) async throws -> [String: Any] {
            try await client.request(method: "POST", path: "/device/connect", body: ["address": address])
        }

        public func disconnect() async throws -> [String: Any] {
            try await client.request(method: "POST", path: "/device/disconnect")
        }

        public func mute() async throws -> [String: Any] {
            try await client.request(method: "POST", path: "/device/mute")
        }

        public func unmute() async throws -> [String: Any] {
            try await client.request(method: "POST", path: "/device/unmute")
        }
    }

    // MARK: - Recordings API

    public var recordings: RecordingsAPI { RecordingsAPI(client: self) }

    public class RecordingsAPI {
        private let client: BeeServiceClient

        init(client: BeeServiceClient) { self.client = client }

        public func list(skip: Int = 0, limit: Int = 100) async throws -> [Recording] {
            let response: [String: Any] = try await client.request(
                method: "GET",
                path: "/recordings?skip=\(skip)&limit=\(limit)"
            )
            // Note: This is simplified - in production use proper Codable structs
            return []
        }

        public func get(id: String) async throws -> Recording {
            try await client.request(method: "GET", path: "/recordings/\(id)")
        }

        public func audioURL(id: String) -> URL? {
            URL(string: "\(client.baseURL)/api/v1/recordings/\(id)/audio")
        }

        public func start() async throws -> [String: Any] {
            try await client.request(method: "POST", path: "/recordings/start")
        }

        public func stop() async throws -> [String: Any] {
            try await client.request(method: "POST", path: "/recordings/stop")
        }
    }

    // MARK: - LLM API

    public var llm: LLMAPI { LLMAPI(client: self) }

    public class LLMAPI {
        private let client: BeeServiceClient

        init(client: BeeServiceClient) { self.client = client }

        public func providers() async throws -> [LLMProvider] {
            let response: [String: Any] = try await client.request(method: "GET", path: "/llm/providers")
            return []
        }

        public func summarize(text: String, temperature: Double = 0.7) async throws -> LLMResponse {
            try await client.request(
                method: "POST",
                path: "/llm/summarize",
                body: ["text": text, "temperature": temperature]
            )
        }

        public func insights(text: String, temperature: Double = 0.7) async throws -> LLMResponse {
            try await client.request(
                method: "POST",
                path: "/llm/insights",
                body: ["text": text, "temperature": temperature]
            )
        }

        public func todos(text: String, temperature: Double = 0.7) async throws -> LLMResponse {
            try await client.request(
                method: "POST",
                path: "/llm/todos",
                body: ["text": text, "temperature": temperature]
            )
        }
    }
}
