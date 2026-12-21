# IPC, SHM & GPU Transport Contracts (`ass` ↔ `ass-tx` ↔ `ass-tx-ui`)

Related requirements: `REQ-FUNC-001`, `REQ-FUNC-002`, `REQ-FUNC-003`, `REQ-TECH-005`, `REQ-TECH-006`, `REQ-TECH-012`, `REQ-SEC-001`, `REQ-SEC-002`, `REQ-SEC-007`, `REQ-PERF-002`, `REQ-PERF-004`.

---

## 1. Control Plane: Binary IPC v3 (`"ASTX"`)

* **Transport**:
  * Linux / macOS: `AF_UNIX` stream socket (`$XDG_RUNTIME_DIR/ass-tx-<id>.sock` or `/tmp/ass-tx-<uid>-<id>.sock`), `umask(0077)` + `chmod 0600`, `SCM_RIGHTS` FD passing.
  * Windows: Named Pipe `\\.\pipe\ass-tx-<id>` with `PIPE_REJECT_REMOTE_CLIENTS`.
  * Up to 4 concurrent clients (`ass` primary + `ass-tx-ui` tagged `ASS_TX_HELLO_FLAG_UI`).
* **Header (`ass_tx_header_t`, packed)**:
  * `magic = 0x58545341u ("ASTX")`, `version = 3u`, `msg_type` (1 byte), `payload_size` (`uint16_t`, max 8192 B), `seq` (`uint64_t`).
  * **Required fix (`REQ-SEC-007`)**: `ipc_unix.c` must validate `out_hdr->version == ASS_TX_VERSION` just like `ipc_win32.c`.
* **24 Message Types**:
  * **Session**: `HELLO ('H')`, `WELCOME ('W')`, `STATS ('T')` (every 250 ms + on state change), `ACK ('K')`, `BYE ('B')`.
  * **Sinks**: `SINK_LIST_REQ ('L')`, `SINK_LIST_RESP ('l')` *(never returns `output_url` or secrets)*, `SINK_CREATE_OR_UPDATE ('U')`, `SINK_DELETE ('D')` *(must be fixed to honor `is_audio`)*, `SINK_START ('S')`, `SINK_END ('E')`.
  * **Encoders & GPU**: `QUERY_ENCODERS ('Q')`, `ENCODERS_RESP ('q')`, `SHARED_VIDEO_SRC ('V')`.
  * **Muxing**: `MUX_MARKER ('C')`, `MUX_SPLIT ('F')`.
  * **Secrets (write-only)**: `SECRET_SET ('P')`, `SECRET_LIST_REQ ('R')`, `SECRET_LIST_RESP ('r')` *(non-empty key names only)*.
  * **Live Audio**: `AUDIO_DELAY ('Y')`, `AUDIO_MUTE ('M')`, `AUDIO_GAIN ('G')` (`0.0..2.0`).
  * **Orphan / UI**: `EXTEND_ORPHAN_TIMEOUT ('X')`, `SPAWN_UI ('I')`.

---

## 2. High-Frequency Data Plane (SHM)

1. **Audio Telemetry (`ass_tx_audio_shm.h`, magic `'ASAU'`, v2)**:
   * Single-writer seqlock (`seq` odd while writing), ~60 Hz cadence.
   * 16 channels: `rms_l/r`, `peak_l/r`, `true_peak_l/r`, `clip_count_l/r`, 512-bin Hann RDFT (`AV_TX_FLOAT_RDFT`), 512-sample waveform, 5 atomic health counters (`frames_captured`, `discontinuities`, `overruns`, `underruns`, `reconnects`).
   * **Required fix (`REQ-FUNC-002`)**: `ass-tx-ui` must open this SHM instead of leaving `telemetry = nullptr`.
2. **Mod PCM Injection (`ass_tx_mod_audio_shm.h`, magic `'AMAU'`, v1)**:
   * Lock-free SPSC ring of `65536` interleaved float32 frames, polled for `source = shm:<id>` slots.

---

## 3. Pragmatic Multi-OS GPU Video Transport (`forksdl`)

| OS | `ass` → `ass-tx` Mechanism | Target Encoders | Current Draft State |
|---|---|---|---|
| **Linux** | PipeWire `ass.v.<id>` + DMA-BUF (`VK_IMAGE_TILING_LINEAR`) + Timeline Semaphore (`OPAQUE_FD`) | NVENC (CUDA interop), VA-API (`DRM_PRIME_2`) | **Zero-copy implemented** (0-frame crash case needs No Signal handling) |
| **Windows** | `ASS_TX_MSG_SHARED_VIDEO_SRC` + `DuplicateHandle` D3D12 Shared Heap + `ID3D12Fence` | NVENC, QSV, AMF, MediaFoundation | **Staging/CPU fallback**: `d3d12_consumer.c` does `D3D12_HEAP_TYPE_READBACK` + `sws_scale` |
| **macOS** | `IOSurfaceRef` + `MTLSharedEvent` over UDS | VideoToolbox | **Stubbed**: `metal_consumer.m` and `encoder.c` video ops are stubs |

---

## 4. `ass-tx.ini` & Secret Isolation

* Sections: `[global]`, `[video_sink:<name>]`, `[audio_sink:<name>]`, `[secrets]`.
* `ass` never reads or writes `ass-tx.ini`: public destinations use `${var}` templates, expanded at `SINK_START` inside `ass-tx`.
* **Critical fix (`REQ-SEC-002`)**: strictly redact/mask `resolved_output` before any `app_info`/`app_error` call in `ass-tx/src/tx/encoder.c`.
