<p align="center">
  <h1 align="center">🗜️ ExtractBot</h1>
  <p align="center">
    <strong>Private Telegram-based Remote Extraction Infrastructure</strong>
  </p>
  <p align="center">
    <a href="https://github.com/neutronexploits">
      <img src="https://img.shields.io/badge/by-@neutronexploits-blue?style=flat-square" alt="Author">
    </a>
    <img src="https://img.shields.io/badge/python-3.11+-green?style=flat-square&logo=python" alt="Python">
    <img src="https://img.shields.io/badge/pyrogram-2.0-orange?style=flat-square" alt="Pyrogram">
    <img src="https://img.shields.io/badge/license-private-red?style=flat-square" alt="License">
  </p>
</p>

---

> **⚠️ This is NOT a simple unzip bot.**
> This is a modular, production-grade remote extraction system designed for private use on an Ubuntu VPS.

---

## ✨ Features

- 📦 **Universal Archive Support** — ZIP, RAR, 7Z, TAR, GZ, BZ2, XZ, ISO, CAB, LZ4, ZST
- 🔐 **Password-Protected Archives** — `/password` command before or during extraction
- 🧩 **Multipart Archives** — `.z01`, `.part1.rar`, `.7z.001`, split ZIPs — send parts then `/done`
- ☁️ **Auto Re-upload** — extracted files sent back to Telegram automatically
- 🗑️ **Auto Cleanup** — temp data purged after 1 hour (configurable)
- 🔒 **Private Access** — whitelist-only, unauthorized users are rejected
- 📊 **Live Status** — progress bars, state tracking, real-time updates
- 🔄 **Retry System** — failed uploads automatically retried in background
- 📝 **Structured Logging** — separate bot.log, error.log, cleanup.log with rotation

---

## 🏗️ Architecture

```
extractbot/
├── main.py                     ← entrypoint (startup/shutdown lifecycle)
├── requirements.txt
├── .env.example
│
├── bot/                        ← Telegram interface layer
│   ├── client.py                  ExtractBot class, handler wiring
│   ├── middleware/auth.py         whitelist filter
│   └── handlers/
│       ├── start.py               /start, /help
│       ├── extract.py             file receiver, /password, /done
│       ├── status.py              /status, /cancel
│       └── admin.py               /cleanup, /stats, /logs
│
├── core/                       ← backend orchestration
│   ├── job_manager.py             state machine + pipeline coordinator
│   ├── states.py                  job state enum + transition rules
│   ├── events.py                  async pub/sub event bus
│   ├── event_hooks.py             event → logging subscriptions
│   ├── errors.py                  structured error hierarchy
│   ├── queue_worker.py            sequential job queue
│   ├── retry_worker.py            failed upload retrier
│   ├── process_manager.py         subprocess lifecycle + kill
│   ├── downloader.py              Telegram file download
│   ├── extraction_engine.py       7z subprocess wrapper
│   ├── multipart.py               split archive detection
│   └── uploader.py                extracted file upload
│
├── storage/                    ← disk management
│   ├── manager.py                 job dirs, metadata, path safety
│   └── cleanup.py                 TTL-based async purge worker
│
├── config/                     ← configuration
│   ├── settings.py                pydantic-settings (.env driven)
│   └── constants.py               extensions, patterns, limits
│
├── utils/                      ← shared utilities
│   ├── logger.py                  rotating file + console logging
│   ├── filesystem.py              safe ops, path traversal guard
│   ├── formatting.py              sizes, durations, progress bars
│   └── validators.py              archive/password/size validation
│
├── data/jobs/<job_id>/         ← runtime (gitignored)
│   ├── metadata.json
│   ├── metrics.json
│   ├── downloads/
│   ├── extracted/
│   └── temp/
│
└── logs/                       ← runtime (gitignored)
    ├── bot.log
    ├── error.log
    └── cleanup.log
```

---

## 🔄 Job Lifecycle

```
QUEUED → DOWNLOADING → EXTRACTING → UPLOADING → COMPLETED → CLEANED
                 ↓
          WAITING_PARTS (multipart)
                 ↓
            EXTRACTING → ...

Any state → FAILED / CANCELLED → CLEANED
```

---

## 🚀 Deployment

### Prerequisites

- Ubuntu VPS (20.04+)
- Python 3.11+
- p7zip-full

### Install

```bash
# Clone
git clone <repo-url> extractbot
cd extractbot

# Dependencies
pip install -r requirements.txt
sudo apt install p7zip-full

# Configure
cp .env.example .env
nano .env  # fill in your values
```

### Configure `.env`

```env
# Get from https://my.telegram.org
API_ID=12345
API_HASH=your_api_hash
BOT_TOKEN=your_bot_token

# Your Telegram user ID (comma-separated for multiple)
AUTHORIZED_USERS=123456789

# Paths (defaults work fine)
DATA_DIR=./data
LOG_DIR=./logs
```

### Run

```bash
python main.py
```

### Run as systemd service (recommended)

```bash
sudo nano /etc/systemd/system/extractbot.service
```

```ini
[Unit]
Description=ExtractBot
After=network.target

[Service]
Type=simple
User=your_user
WorkingDirectory=/path/to/extractbot
ExecStart=/usr/bin/python3 main.py
Restart=on-failure
RestartSec=10

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl enable extractbot
sudo systemctl start extractbot
sudo systemctl status extractbot
```

---

## 🤖 Bot Commands

| Command | Description |
|---|---|
| `/start` | Show help and usage |
| `/password <pwd>` | Set password for current/next extraction |
| `/done` | Finalize multipart upload → start extraction |
| `/status` | Show active job state |
| `/cancel` | Cancel active job |
| `/cleanup` | Force-purge all finished jobs |
| `/stats` | Show server resource usage |
| `/logs` | View last 30 lines of bot.log |

---

## 📦 Supported Formats

| Format | Extension | Password | Multipart |
|---|---|---|---|
| ZIP | `.zip` | ✅ | ✅ `.z01, .z02…` |
| RAR | `.rar` | ✅ | ✅ `.part1.rar, .part2.rar…` |
| 7-Zip | `.7z` | ✅ | ✅ `.7z.001, .7z.002…` |
| TAR | `.tar` | ❌ | ❌ |
| GZip | `.gz, .tar.gz, .tgz` | ❌ | ❌ |
| BZip2 | `.bz2, .tar.bz2` | ❌ | ❌ |
| XZ | `.xz, .tar.xz` | ❌ | ❌ |
| ISO | `.iso` | ❌ | ❌ |
| CAB | `.cab` | ❌ | ❌ |
| LZ4 | `.lz4` | ❌ | ❌ |
| Zstandard | `.zst` | ❌ | ❌ |

---

## ⚙️ Configuration Reference

| Variable | Default | Description |
|---|---|---|
| `API_ID` | — | Telegram API ID |
| `API_HASH` | — | Telegram API hash |
| `BOT_TOKEN` | — | Bot token from @BotFather |
| `AUTHORIZED_USERS` | `[]` | Comma-separated user IDs |
| `DATA_DIR` | `./data` | Job storage directory |
| `LOG_DIR` | `./logs` | Log file directory |
| `JOB_TTL_SECONDS` | `3600` | Hard TTL for any job (1 hour) |
| `MAX_JOB_SIZE_MB` | `4096` | Max total job size |
| `MAX_UPLOAD_SIZE_MB` | `2048` | Telegram file size limit |
| `EXTRACTION_TIMEOUT` | `600` | Max extraction time (10 min) |
| `CLEANUP_INTERVAL_SECONDS` | `300` | Cleanup scan interval |
| `DONE_CLEANUP_SECONDS` | `600` | Cleanup delay after completion |
| `FAILED_CLEANUP_SECONDS` | `1800` | Cleanup delay after failure |
| `LOG_LEVEL` | `DEBUG` | Logging verbosity |
| `MIN_FREE_DISK_MB` | `500` | Minimum free disk space |

---

## 🔒 Security

- **Whitelist-only access** — only `AUTHORIZED_USERS` can interact
- **Path traversal protection** — all file paths validated against base directory
- **No raw exceptions** — structured error types, nothing leaks to users
- **Auto-cleanup** — no data persists beyond TTL
- **Private bot** — not designed for public deployment

---

## 📐 Design Principles

- **Modular** — each file has one responsibility
- **Layered** — bot → core → storage → utils (no upward imports)
- **Async-safe** — all I/O is async, no blocking calls
- **Event-driven** — internal event bus for loose coupling
- **Recoverable** — retry worker handles transient failures
- **Observable** — structured logging at every pipeline stage

---

## 👤 Author

Built by **[@neutronexploits](https://github.com/neutronexploits)**

---

## 📄 License

**Private** — This software is for personal use only. Not licensed for redistribution.
