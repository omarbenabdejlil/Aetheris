package main

import (
	"bytes"
	"encoding/json"
	"flag"
	"io"
	"log"
	"net/http"
	"os"
	"os/signal"
	"syscall"
	"time"
)

// TelemetryEvent mirrors the backend telemetry ingestion schema
type TelemetryEvent struct {
	ClientID   string  `json:"client_id"`
	Host       string  `json:"host"`
	Timestamp  float64 `json:"timestamp"`
	Level      string  `json:"level"`
	Message    string  `json:"message"`
	SourceIP   string  `json:"source_ip,omitempty"`
	TargetUser string  `json:"target_user,omitempty"`
	StatusCode int     `json:"status_code,omitempty"`
	Endpoint   string  `json:"endpoint,omitempty"`
	DurationMS float64 `json:"duration_ms,omitempty"`
}

type TelemetryBatch struct {
	ClientID string           `json:"client_id"`
	Events   []TelemetryEvent `json:"events"`
}

type AgentConfig struct {
	ClientID string
	Endpoint string
	LogFile  string
	APIKey   string
	Hostname string
}

func getEnvOrDefault(envKey, defaultVal string) string {
	if val := os.Getenv(envKey); val != "" {
		return val
	}
	return defaultVal
}

func main() {
	defaultClientID := getEnvOrDefault("AETHERIS_CLIENT_ID", "demo-client-corp")
	defaultEndpoint := getEnvOrDefault("AETHERIS_ENDPOINT", "http://127.0.0.1:8088/api/v1/telemetry/batch")
	defaultLogFile := getEnvOrDefault("AETHERIS_LOG_FILE", "./mock_client.log")
	defaultAPIKey := getEnvOrDefault("AETHERIS_API_KEY", "")

	clientID := flag.String("client-id", defaultClientID, "Unique client account identifier (env: AETHERIS_CLIENT_ID)")
	endpoint := flag.String("endpoint", defaultEndpoint, "Aetheris ingestion endpoint (env: AETHERIS_ENDPOINT)")
	logFile := flag.String("log-file", defaultLogFile, "Log file path to watch and forward (env: AETHERIS_LOG_FILE)")
	apiKey := flag.String("api-key", defaultAPIKey, "Client authentication key (env: AETHERIS_API_KEY)")
	flag.Parse()

	hostname, err := os.Hostname()
	if err != nil {
		hostname = "edge-node"
	}
	if envNode := os.Getenv("NODE_NAME"); envNode != "" {
		hostname = envNode + "/" + hostname
	}

	cfg := AgentConfig{
		ClientID: *clientID,
		Endpoint: *endpoint,
		LogFile:  *logFile,
		APIKey:   *apiKey,
		Hostname: hostname,
	}

	log.Printf("[Aetheris Agent v1.2.0] Initialized for client: %s on node/host: %s", cfg.ClientID, cfg.Hostname)
	log.Printf("[Aetheris Agent] Ingestion target: %s", cfg.Endpoint)
	log.Printf("[Aetheris Agent] Watching log target: %s", cfg.LogFile)

	// Channel for batch ingestion
	eventCh := make(chan TelemetryEvent, 2000)

	// Start log tailer
	go tailLogFile(cfg, eventCh)

	// Start batch sender worker
	go batchDispatcher(cfg, eventCh)

	// Handle graceful shutdown
	sigCh := make(chan os.Signal, 1)
	signal.Notify(sigCh, os.Interrupt, syscall.SIGTERM)
	<-sigCh
	log.Println("[Aetheris Agent] Received shutdown signal. Exiting.")
}

func tailLogFile(cfg AgentConfig, eventCh chan<- TelemetryEvent) {
	var offset int64 = 0

	for {
		file, err := os.Open(cfg.LogFile)
		if err != nil {
			time.Sleep(1 * time.Second)
			continue
		}

		fi, err := file.Stat()
		if err == nil && fi.Size() < offset {
			offset = 0 // file truncated or rotated
		}

		file.Seek(offset, io.SeekStart)
		buf := make([]byte, 4096)
		for {
			n, err := file.Read(buf)
			if n > 0 {
				offset += int64(n)
				event := TelemetryEvent{
					ClientID:  cfg.ClientID,
					Host:      cfg.Hostname,
					Timestamp: float64(time.Now().Unix()),
					Level:     "INFO",
					Message:   string(buf[:n]),
				}
				eventCh <- event
			}
			if err != nil {
				break
			}
		}
		file.Close()
		time.Sleep(500 * time.Millisecond)
	}
}

func batchDispatcher(cfg AgentConfig, eventCh <-chan TelemetryEvent) {
	ticker := time.NewTicker(2 * time.Second)
	defer ticker.Stop()

	var batch []TelemetryEvent
	client := &http.Client{Timeout: 6 * time.Second}

	for {
		select {
		case evt := <-eventCh:
			batch = append(batch, evt)
			if len(batch) >= 50 {
				sendBatch(client, cfg, batch)
				batch = nil
			}
		case <-ticker.C:
			if len(batch) > 0 {
				sendBatch(client, cfg, batch)
				batch = nil
			}
		}
	}
}

func sendBatch(client *http.Client, cfg AgentConfig, events []TelemetryEvent) {
	payload := TelemetryBatch{
		ClientID: cfg.ClientID,
		Events:   events,
	}

	data, err := json.Marshal(payload)
	if err != nil {
		log.Printf("[Agent Error] Marshal failed: %v", err)
		return
	}

	req, err := http.NewRequest("POST", cfg.Endpoint, bytes.NewBuffer(data))
	if err != nil {
		log.Printf("[Agent Error] Request create failed: %v", err)
		return
	}

	req.Header.Set("Content-Type", "application/json")
	req.Header.Set("User-Agent", "Aetheris-EdgeAgent/1.2.0")
	if cfg.APIKey != "" {
		req.Header.Set("X-Aetheris-Key", cfg.APIKey)
	}

	resp, err := client.Do(req)
	if err != nil {
		log.Printf("[Agent Warning] Ingestion endpoint unreachable: %v", err)
		return
	}
	defer resp.Body.Close()

	if resp.StatusCode == http.StatusOK {
		log.Printf("[Agent Stream] Dispatched %d events to Core Engine", len(events))
	} else {
		log.Printf("[Agent Warning] Ingestion rejected with status %d", resp.StatusCode)
	}
}
