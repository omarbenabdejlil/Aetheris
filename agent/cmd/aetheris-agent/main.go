package main

import (
	"bytes"
	"encoding/json"
	"flag"
	"fmt"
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
	Hostname string
}

func main() {
	clientID := flag.String("client-id", "demo-client-corp", "Unique client account identifier")
	endpoint := flag.String("endpoint", "http://127.0.0.1:8088/api/v1/telemetry/batch", "Aetheris ingestion endpoint")
	logFile := flag.String("log-file", "./mock_client.log", "Log file path to watch and forward")
	flag.Parse()

	hostname, err := os.Hostname()
	if err != nil {
		hostname = "edge-node"
	}

	cfg := AgentConfig{
		ClientID: *clientID,
		Endpoint: *endpoint,
		LogFile:  *logFile,
		Hostname: hostname,
	}

	log.Printf("[Aetheris Agent v1.0.0] Initialized for client: %s on host: %s", cfg.ClientID, cfg.Hostname)
	log.Printf("[Aetheris Agent] Forwarding target: %s", cfg.Endpoint)

	// Channel for batch ingestion
	eventCh := make(chan TelemetryEvent, 1000)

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
			offset = 0 // file truncated / rotated
		}

		file.Seek(offset, io.SeekStart)
		buf := make([]byte, 4096)
		for {
			n, err := file.Read(buf)
			if n > 0 {
				offset += int64(n)
				// Create telemetry event from read chunk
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
	client := &http.Client{Timeout: 5 * time.Second}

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

	resp, err := client.Post(cfg.Endpoint, "application/json", bytes.NewBuffer(data))
	if err != nil {
		log.Printf("[Agent Warning] Ingestion endpoint unreachable: %v", err)
		return
	}
	defer resp.Body.Close()

	if resp.StatusCode == http.StatusOK {
		log.Printf("[Agent Stream] Dispatched %d events to Core Engine", len(events))
	}
}
