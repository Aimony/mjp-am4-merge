# MJP-AM4 视频处理与转码工具 (MJP-AM4 Video Processor)

## 1. 项目概述

本项目是一个专门用于处理专有/遗留媒体格式 **.mjp** (Motion JPEG Video Stream) 与 **.am4** (Audio Stream) 的转换工具。针对早期 MP4/MP3 播放器及行车记录仪中常见的非标准视频格式，本工具通过深度字节流分析提取并修复不完整的 JPEG 帧，利用音频时基（Time Base）重构视频帧率，最终通过 FFmpeg 封装为符合 ISO/IEC 14496-14 标准的 H.264/AAC MP4 容器，实现老旧视频资料的数字化修复与保存。

## 2. 核心功能

### 2.1 MJP 视频流修复
- **基于二进制特征扫描**：从 MJP 流中提取 JPEG 序列
- **自适应帧修复**：自动识别缺失 Huffman 表/量化表的"残疾帧"，并利用"帧头移植"算法进行重构
- **支持批量处理**：多个文件同时处理

### 2.2 AM4 音频解码
- **解析封装 ADPCM 数据**：处理 AM4 容器中的音频数据
- **强制转码为标准 PCM**：生成 pcm_s16le 格式 WAV，确保兼容性

### 2.3 高精度音画同步
- **基于音频物理时长的动态帧率计算**：解决原始文件无时间戳（PTS/DTS）导致的音画不同步问题
- **精确对齐**：确保视频流与音频流在时间轴上精确对齐

## 3. 快速开始

> [!IMPORTANT]
> 本工具需要安装 **FFmpeg** 和 **Python 3.12 及以上版本**。

### 3.1 依赖环境

| 依赖项 | 版本要求 | 说明 |
|--------|---------|------|
| **操作系统** | - | Windows 10/11, Linux, macOS |
| **Python** | 3.12+ | 标准库支持：os, subprocess, wave, contextlib, pathlib |
| **FFmpeg** | 4.0+ | 必须配置在系统 PATH 环境变量中 |

**FFmpeg 安装指南**

- **Windows**: 使用 Chocolatey (`choco install ffmpeg`) 或手动下载并添加至 PATH
- **Linux**: `sudo apt install ffmpeg`
- **macOS**: `brew install ffmpeg`

### 3.2 配置与运行

本工具无需安装第三方 Python 包。使用前请编辑脚本顶部的配置区：

```python
# =================配置区=================
mjp_input_dir = r'C:\Users\YourName\Desktop\MJP_Source'   # MJP 源文件目录
am4_input_dir = r'C:\Users\YourName\Desktop\AM4_Source'   # AM4 源文件目录
output_base_dir = Path.home() / 'Desktop' / 'output'      # 输出目录
# =======================================
```

**运行方式：**

#### 批量转换模式 (推荐)

```bash
python mjp_convert.py
```

脚本将自动匹配目录下的同名 `.mjp` 和 `.am4` 文件进行处理。



## 4. 核心技术原理

### 4.1 MJP 视频流解析与帧修复

MJP 文件本质上是连续的 JPEG 图像流。在特定嵌入式设备中，为节省存储带宽，后续帧通常省略量化表和霍夫曼表，导致标准解码器无法识别。

#### 4.1.1 字节流扫描 (Byte Stream Scanning)

脚本以二进制模式读取 MJP 文件，基于 JPEG 标准标记定位帧边界：

| 标记 | 十六进制 | 说明 |
|------|---------|------|
| **SOI** | `0xFF 0xD8` | Start of Image |
| **EOI** | `0xFF 0xD9` | End of Image |
| **SOS** | `0xFF 0xDA` | Start of Scan |
| **SOF0** | `0xFF 0xC0` | Start of Frame (用于判定帧头完整性) |

#### 4.1.2 帧头移植算法 (Header Grafting Algorithm)

针对每一个截取的字节块，系统执行以下逻辑：

1. **完整性判定**: 检查数据块是否包含 SOF0
2. **完整帧 (Reference Frame)**: 包含完整 Header。提取从 SOI 到 SOS 之前的数据作为 `master_header` (全局模板)
3. **残缺帧 (Delta Frame)**: 缺失 Header，仅包含扫描数据

**重构逻辑**: 若检测到残缺帧，执行二进制拼接操作：

$$Frame_{new} = Header_{master} + Payload_{raw}[Offset:]$$

其中 $Offset$ 指向去除原始缩略头后的有效数据起始位置。此操作将私有协议流重构为符合 ISO/IEC 10918-1 标准的 JPEG 文件。

### 4.2 音画同步与可变帧率适配

由于原始系统不包含显式的时间戳信息，直接合并会导致音画不同步。本工具采用"音频主导的时基对齐"策略。

#### 4.2.1 精确时长计算

调用 FFmpeg 将 AM4 解码为 PCM WAV，通过 `wave` 库读取帧数 ($N_{audio}$) 与采样率 ($Rate_{sample}$)，计算精确物理时长 ($T$):

$$T = \frac{N_{audio}}{Rate_{sample}}$$

#### 4.2.2 帧率逆推 (FPS Derivation)

统计提取出的有效视频帧总数 ($N_{video}$)，计算理论帧率 ($FPS_{target}$):

$$FPS_{target} = \frac{N_{video}}{T}$$

该计算结果（如 14.6341 fps）将被传递给 FFmpeg 的 `-r` 参数，强制视频流在时间轴上线性映射以匹配音频长度。

### 4.3 处理流程图

```mermaid
graph TD
    A[读取 MJP 文件] --> B[二进制扫描定位帧]
    B --> C{检查 Header 完整性}
    C -->|完整 | D[保存 Header 模板]
    C -->|残缺 | E{存在模板？}
    E -->|是 | F[移植 Header + 拼接数据]
    E -->|否 | G[跳过帧]
    D --> H[输出 JPEG 文件]
    F --> H
    H --> I[生成帧序列]
    
    J[读取 AM4 文件] --> K[FFmpeg 解码为 WAV]
    K --> L[计算音频时长 T]
    I --> M[统计总帧数 N]
    L & M --> N[计算 FPS = N / T]
    N --> O[FFmpeg 合并 H.264/AAC]
    O --> P[输出 MP4]
```



## 5. 常见问题 (FAQ)

### Q1: 提取的帧数为 0

**原因**: MJP 文件头损坏或非标准 MJP 格式  
**排查**: 使用十六进制编辑器查看文件是否包含 `FF D8` 和 `FF D9` 标记

### Q2: 视频播放速度异常（快进/慢放）

**原因**: AM4 文件缺失或音频流损坏，导致无法计算正确时长，系统使用了默认帧率  
**解决**: 检查日志中"音频时长"是否为 0，尝试使用其他播放器验证源 AM4 文件

### Q3: 合并后的视频音画不同步

**原因**: 视频中存在大量无法修复的坏帧（被跳过），导致视频流实际内容少于音频流  
**解决**: 检查控制台输出的"警告：发现不完整帧"数量

## 6. 输出规格

| 类别 | 规格 |
|------|------|
| **容器** | MP4 (ISO/IEC 14496-14) |
| **视频** | H.264 (High Profile), YUV420p |
| **音频** | AAC (LC), 128kbps |
| **同步** | -shortest 模式，杜绝静音黑屏尾巴 |

## 7. 许可证

MIT