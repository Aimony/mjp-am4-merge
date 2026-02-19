# MJP-AM4 Video Processor & Transcoding Tool

## 1. Project Overview

This project is a specialized conversion tool for processing proprietary/legacy media formats **.mjp** (Motion JPEG Video Stream) and **.am4** (Audio Stream). Targeting non-standard video formats commonly found in early MP4/MP3 players and dashcams, this tool extracts and repairs incomplete JPEG frames through deep byte-stream analysis, reconstructs video frame rates using audio time base, and finally encapsulates them into H.264/AAC MP4 containers compliant with ISO/IEC 14496-14 standards through FFmpeg, enabling digital restoration and preservation of legacy video materials.

## 2. Core Features

### 2.1 MJP Video Stream Repair
- **Binary Feature Scanning**: Extract JPEG sequences from MJP streams
- **Adaptive Frame Repair**: Automatically identify "disabled frames" missing Huffman tables/quantization tables and reconstruct them using the "Header Grafting" algorithm
- **Batch Processing Support**: Process multiple files simultaneously

### 2.2 AM4 Audio Decoding
- **Parse Encapsulated ADPCM Data**: Process audio data in AM4 containers
- **Force Transcode to Standard PCM**: Generate pcm_s16le format WAV for compatibility

### 2.3 High-Precision Audio-Video Synchronization
- **Dynamic Frame Rate Calculation Based on Audio Physical Duration**: Solve audio-video synchronization issues caused by original files lacking timestamps (PTS/DTS)
- **Precise Alignment**: Ensure precise alignment of video and audio streams on the timeline

## 3. Quick Start

> [!IMPORTANT]
> This tool requires **FFmpeg** and **Python 3.12 or higher** to be installed.

### 3.1 Dependencies

| Dependency | Version Requirement | Description |
|------------|---------------------|-------------|
| **Operating System** | - | Windows 10/11, Linux, macOS |
| **Python** | 3.12+ | Standard library support: os, subprocess, wave, contextlib, pathlib |
| **FFmpeg** | 4.0+ | Must be configured in system PATH environment variable |

**FFmpeg Installation Guide**

- **Windows**: Use Chocolatey (`choco install ffmpeg`) or download manually and add to PATH
- **Linux**: `sudo apt install ffmpeg`
- **macOS**: `brew install ffmpeg`

### 3.2 Configuration & Execution

This tool does not require third-party Python packages. Please edit the configuration section at the top of the script before use:

```python
# ================= Configuration =================
mjp_input_dir = r'C:\Users\YourName\Desktop\MJP_Source'   # MJP source files directory
am4_input_dir = r'C:\Users\YourName\Desktop\AM4_Source'   # AM4 source files directory
output_base_dir = Path.home() / 'Desktop' / 'output'      # Output directory
# ================================================
```

**Execution Methods:**

#### Batch Conversion Mode (Recommended)

```bash
python mjp_convert.py
```

The script will automatically match files with the same name `.mjp` and `.am4` in the directories for processing.

## 4. Core Technical Principles

### 4.1 MJP Video Stream Parsing & Frame Repair

MJP files are essentially continuous JPEG image streams. In specific embedded devices, subsequent frames often omit quantization tables and Huffman tables to save storage bandwidth, causing standard decoders to fail recognition.

#### 4.1.1 Byte Stream Scanning

The script reads MJP files in binary mode, locating frame boundaries based on JPEG standard markers:

| Marker | Hexadecimal | Description |
|--------|-------------|-------------|
| **SOI** | `0xFF 0xD8` | Start of Image |
| **EOI** | `0xFF 0xD9` | End of Image |
| **SOS** | `0xFF 0xDA` | Start of Scan |
| **SOF0** | `0xFF 0xC0` | Start of Frame (used to determine frame header integrity) |

#### 4.1.2 Header Grafting Algorithm

For each captured byte block, the system executes the following logic:

1. **Integrity Determination**: Check if the data block contains SOF0
2. **Complete Frame (Reference Frame)**: Contains complete Header. Extract data from SOI to before SOS as `master_header` (global template)
3. **Incomplete Frame (Delta Frame)**: Missing Header, contains only scan data

**Reconstruction Logic**: If an incomplete frame is detected, perform binary concatenation:

$$Frame_{new} = Header_{master} + Payload_{raw}[Offset:]$$

Where $Offset$ points to the valid data starting position after removing the original thumbnail header. This operation reconstructs the private protocol stream into JPEG files compliant with ISO/IEC 10918-1 standards.

### 4.2 Audio-Video Synchronization & Variable Frame Rate Adaptation

Since the original system does not contain explicit timestamp information, direct merging would cause audio-video desynchronization. This tool adopts an "audio-dominated time base alignment" strategy.

#### 4.2.1 Precise Duration Calculation

Call FFmpeg to decode AM4 to PCM WAV, read frame count ($N_{audio}$) and sample rate ($Rate_{sample}$) through the `wave` library, and calculate precise physical duration ($T$):

$$T = \frac{N_{audio}}{Rate_{sample}}$$

#### 4.2.2 Frame Rate Derivation (FPS Derivation)

Count the total number of valid video frames extracted ($N_{video}$), and calculate the theoretical frame rate ($FPS_{target}$):

$$FPS_{target} = \frac{N_{video}}{T}$$

This calculation result (e.g., 14.6341 fps) will be passed to FFmpeg's `-r` parameter, forcing the video stream to map linearly on the timeline to match the audio length.

### 4.3 Processing Flowchart

```mermaid
graph TD
    A[Read MJP File] --> B[Binary Scan Locate Frames]
    B --> C{Check Header Integrity}
    C -->|Complete| D[Save Header Template]
    C -->|Incomplete| E{Template Exists?}
    E -->|Yes| F[Graft Header + Concatenate Data]
    E -->|No| G[Skip Frame]
    D --> H[Output JPEG Files]
    F --> H
    H --> I[Generate Frame Sequence]
    
    J[Read AM4 File] --> K[FFmpeg Decode to WAV]
    K --> L[Calculate Audio Duration T]
    I --> M[Count Total Frames N]
    L & M --> N[Calculate FPS = N / T]
    N --> O[FFmpeg Merge H.264/AAC]
    O --> P[Output MP4]
```

## 5. Frequently Asked Questions (FAQ)

### Q1: Extracted frame count is 0

**Cause**: MJP file header corrupted or non-standard MJP format  
**Troubleshooting**: Use a hex editor to check if the file contains `FF D8` and `FF D9` markers

### Q2: Abnormal video playback speed (fast-forward/slow-motion)

**Cause**: AM4 file missing or audio stream corrupted, unable to calculate correct duration, system used default frame rate  
**Solution**: Check if "audio duration" in the log is 0, try verifying the source AM4 file with another player

### Q3: Audio-video desynchronization in merged video

**Cause**: Large number of unrepairable bad frames in video (skipped), causing actual video stream content to be less than audio stream  
**Solution**: Check the console output for "Warning: Incomplete frame detected" count

## 6. Output Specifications

| Category | Specification |
|----------|---------------|
| **Container** | MP4 (ISO/IEC 14496-14) |
| **Video** | H.264 (High Profile), YUV420p |
| **Audio** | AAC (LC), 128kbps |
| **Synchronization** | -shortest mode, eliminates silent black screen tails |

## 7. License

MIT
