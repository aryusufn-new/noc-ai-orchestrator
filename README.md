# 🤖 NOC AI Orchestrator (v1)

Platform **NOC Automation & Karyawan AI** yang terintegrasi dengan `mikrotik-cloud-nms` dan `mikrotik-dashboard`.

## Fitur Utama
- **Command Center**: Ringkasan armada, insiden terkorelasi, dan antrean approval.
- **Karyawan AI Chat (ChatOps)**: Tanya status jaringan & diagnosa (mendukung Gemini, OpenAI, Ollama, dan Built-in NOC fallback).
- **Approval Gate (Human-in-the-Loop)**: Aksi berisiko wajib disetujui dari Dashboard atau tombol Telegram.
- **Rule Engine**: Aturan `IF-THEN` dengan *cooldown* anti-flap.
- **Telegram NOC Bot**: Alert otomatis + tombol `[✅ Approve]` / `[❌ Tolak]` + chat langsung.

## Jalankan di Docker
```bash
docker compose up -d --build
```
Akses UI di: `http://localhost:8083`

