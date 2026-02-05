/**
 * Bee Service TypeScript Client
 *
 * Lightweight client for mobile apps (React Native, web).
 * No external dependencies - uses native fetch.
 *
 * Usage:
 *   const client = new BeeServiceClient('http://192.168.1.100:8000');
 *   await client.device.connect();
 *   await client.recordings.start();
 */

// Types
export interface DeviceStatus {
  connected: boolean;
  address?: string;
  battery_level?: number;
  charging?: boolean;
  state?: string;
}

export interface DeviceInfo {
  connected: boolean;
  address?: string;
  device_id?: string;
  firmware?: { major: number; minor: number; patch: number };
  battery?: { level: number; charging: boolean };
  status?: { state: string; codec: string };
  bitrate?: number;
}

export interface Recording {
  id: string;
  created_at: string;
  duration_seconds?: number;
  codec: string;
  file_size_bytes: number;
  status: string;
  title?: string;
  notes?: string;
}

export interface Transcript {
  id: string;
  recording_id: string;
  created_at: string;
  text: string;
  segments: Array<{
    start: number;
    end: number;
    text: string;
    confidence?: number;
  }>;
  language: string;
  model: string;
  status: string;
}

export interface LLMProvider {
  name: string;
  type: string;
  available: boolean;
  active: boolean;
}

export interface LLMResponse {
  content: string;
  model: string;
  provider: string;
  usage: Record<string, number>;
}

export interface Message {
  role: 'system' | 'user' | 'assistant';
  content: string;
}

// WebSocket event types
export type BeeEvent =
  | { type: 'device_connected'; data: { address: string } }
  | { type: 'device_disconnected'; data: {} }
  | { type: 'battery_update'; data: { level: number; charging: boolean } }
  | { type: 'button_double_press'; data: { action: string } }
  | { type: 'button_hold'; data: { pressed: boolean } }
  | { type: 'device_state_change'; data: { state: string; codec: string } }
  | { type: 'recording_started'; data: { recording_id: string } }
  | { type: 'recording_stopped'; data: { recording_id: string; duration: number } }
  | { type: 'audio_chunk'; data: { size: number } };

type EventCallback = (event: BeeEvent) => void;

/**
 * Bee Service API Client
 */
export class BeeServiceClient {
  private baseUrl: string;
  private ws: WebSocket | null = null;
  private eventCallbacks: EventCallback[] = [];

  constructor(baseUrl: string = 'http://localhost:8000') {
    this.baseUrl = baseUrl.replace(/\/$/, '');
  }

  // Helper methods
  private async request<T>(
    method: string,
    path: string,
    body?: unknown
  ): Promise<T> {
    const url = `${this.baseUrl}/api/v1${path}`;
    const options: RequestInit = {
      method,
      headers: { 'Content-Type': 'application/json' },
    };
    if (body) {
      options.body = JSON.stringify(body);
    }

    const response = await fetch(url, options);
    if (!response.ok) {
      const error = await response.json().catch(() => ({}));
      throw new Error(error.detail || `HTTP ${response.status}`);
    }
    return response.json();
  }

  private get<T>(path: string) {
    return this.request<T>('GET', path);
  }

  private post<T>(path: string, body?: unknown) {
    return this.request<T>('POST', path, body);
  }

  private delete<T>(path: string) {
    return this.request<T>('DELETE', path);
  }

  // ==========================================================================
  // Health
  // ==========================================================================

  health = {
    check: () => this.get<{ status: string; service: string }>('/health'),
    ble: () => this.get<{ status: string; connected: boolean; device_id?: string }>('/health/ble'),
    llm: () => this.get<{ status: string; active_provider?: string; providers: LLMProvider[] }>('/health/llm'),
  };

  // ==========================================================================
  // Device
  // ==========================================================================

  device = {
    status: () => this.get<DeviceStatus>('/device/status'),
    info: () => this.get<DeviceInfo>('/device/info'),
    scan: (timeout = 10) => this.post<{ found: boolean; address?: string }>(`/device/scan?timeout=${timeout}`),
    connect: (address?: string) => this.post<{ status: string; address?: string }>('/device/connect', { address }),
    disconnect: () => this.post<{ status: string }>('/device/disconnect'),
    mute: () => this.post<{ status: string }>('/device/mute'),
    unmute: () => this.post<{ status: string }>('/device/unmute'),
    powerOff: () => this.post<{ status: string }>('/device/power-off'),
    refresh: () => this.post<DeviceInfo>('/device/refresh'),
  };

  // ==========================================================================
  // Recordings
  // ==========================================================================

  recordings = {
    list: (skip = 0, limit = 100) =>
      this.get<{ data: Recording[]; count: number }>(`/recordings?skip=${skip}&limit=${limit}`),
    get: (id: string) => this.get<Recording>(`/recordings/${id}`),
    getAudioUrl: (id: string) => `${this.baseUrl}/api/v1/recordings/${id}/audio`,
    start: () => this.post<{ recording_id: string; status: string }>('/recordings/start'),
    stop: () =>
      this.post<{ recording_id: string; duration_seconds: number; frame_count: number }>('/recordings/stop'),
    update: (id: string, data: { title?: string; notes?: string }) =>
      this.post<Recording>(`/recordings/${id}`, data),
    delete: (id: string) => this.delete<{ status: string }>(`/recordings/${id}`),
    currentStatus: () => this.get<{ recording: boolean; [key: string]: unknown }>('/recordings/current/status'),
  };

  // ==========================================================================
  // Transcripts
  // ==========================================================================

  transcripts = {
    list: (skip = 0, limit = 100) =>
      this.get<{ data: Transcript[]; count: number }>(`/transcripts?skip=${skip}&limit=${limit}`),
    get: (id: string) => this.get<Transcript>(`/transcripts/${id}`),
    create: (recordingId: string, language?: string) =>
      this.post<Transcript>('/transcripts', { recording_id: recordingId, language }),
    delete: (id: string) => this.delete<{ status: string }>(`/transcripts/${id}`),
    forRecording: (recordingId: string) =>
      this.get<{ data: Transcript[]; count: number }>(`/transcripts/recording/${recordingId}`),
  };

  // ==========================================================================
  // LLM
  // ==========================================================================

  llm = {
    providers: () => this.get<{ providers: LLMProvider[]; active?: string }>('/llm/providers'),
    addProvider: (config: {
      type: 'ollama' | 'openai' | 'anthropic' | 'remote' | 'local-server';
      name: string;
      base_url?: string;
      api_key?: string;
      model?: string;
      device_name?: string;
      set_active?: boolean;
    }) => this.post<{ status: string; name: string }>('/llm/providers', config),
    removeProvider: (name: string) => this.delete<{ status: string }>(`/llm/providers/${name}`),
    activate: (name: string) => this.post<{ status: string }>(`/llm/providers/${name}/activate`),
    generate: (messages: Message[], options?: { temperature?: number; max_tokens?: number; provider?: string }) =>
      this.post<LLMResponse>('/llm/generate', { messages, ...options }),
    summarize: (text: string, options?: { temperature?: number; provider?: string }) =>
      this.post<LLMResponse>('/llm/summarize', { text, ...options }),
    insights: (text: string, options?: { temperature?: number; provider?: string }) =>
      this.post<LLMResponse>('/llm/insights', { text, ...options }),
    todos: (text: string, options?: { temperature?: number; provider?: string }) =>
      this.post<LLMResponse>('/llm/todos', { text, ...options }),
    search: (query: string, context: string, options?: { temperature?: number; provider?: string }) =>
      this.post<LLMResponse>('/llm/search', { query, context, ...options }),
  };

  // ==========================================================================
  // WebSocket Events
  // ==========================================================================

  /**
   * Connect to WebSocket for real-time events
   */
  connectEvents(): Promise<void> {
    return new Promise((resolve, reject) => {
      const wsUrl = this.baseUrl.replace(/^http/, 'ws') + '/ws/events';
      this.ws = new WebSocket(wsUrl);

      this.ws.onopen = () => {
        console.log('WebSocket connected');
        resolve();
      };

      this.ws.onerror = (error) => {
        console.error('WebSocket error:', error);
        reject(error);
      };

      this.ws.onmessage = (event) => {
        try {
          const data = JSON.parse(event.data) as BeeEvent;
          this.eventCallbacks.forEach((cb) => cb(data));
        } catch (e) {
          console.error('Failed to parse WebSocket message:', e);
        }
      };

      this.ws.onclose = () => {
        console.log('WebSocket disconnected');
        this.ws = null;
      };
    });
  }

  /**
   * Disconnect WebSocket
   */
  disconnectEvents(): void {
    if (this.ws) {
      this.ws.close();
      this.ws = null;
    }
  }

  /**
   * Subscribe to real-time events
   */
  onEvent(callback: EventCallback): () => void {
    this.eventCallbacks.push(callback);
    return () => {
      this.eventCallbacks = this.eventCallbacks.filter((cb) => cb !== callback);
    };
  }

  /**
   * Check if WebSocket is connected
   */
  get eventsConnected(): boolean {
    return this.ws !== null && this.ws.readyState === WebSocket.OPEN;
  }
}

// Default export
export default BeeServiceClient;
