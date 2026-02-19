import os
import subprocess
import wave
import contextlib
from pathlib import Path

# =================配置区=================
mjp_input_dir = r'C:\Users\YourName\Desktop\MJP - 副本'                    # MJP 文件所在的目录
am4_input_dir = r'C:\Users\YourName\Desktop\AM4 - 副本'                    # AM4 文件所在的目录
output_base_dir = Path.home() / 'Desktop' / 'mjp-am4-merge'  # 输出到桌面的 mjp-am4-merge 文件夹
# =======================================

def fix_and_convert_mjp(input_file, output_dir, output_video, video_name):
    if not os.path.exists(output_dir):
        os.makedirs(output_dir)

    with open(input_file, 'rb') as f:
        data = f.read()

    # JPEG 标记
    SOI = b'\xff\xd8'  # Start of Image
    EOI = b'\xff\xd9'  # End of Image
    SOS = b'\xff\xda'  # Start of Scan (图像数据开始的地方)
    
    start_pos = 0
    count = 0
    
    # 用于存储第一帧的"骨架"（Header）
    # 通常 Header 是从 SOI (FF D8) 开始，一直到 SOS (FF DA) 之前
    master_header = None
    
    print(f"正在深度分析 MJP 结构：{input_file} ...")

    while True:
        # 1. 找开头 FF D8
        start_index = data.find(SOI, start_pos)
        if start_index == -1:
            break
            
        # 2. 找结尾 FF D9
        end_index = data.find(EOI, start_index)
        if end_index == -1:
            break
        
        # 提取原始数据块
        raw_frame = data[start_index : end_index + 2]
        
        # 3. 检查这一帧是否完整（有没有 SOS 扫描头？）
        sos_index = raw_frame.find(SOS)
        
        # 这里的关键逻辑：判断是否有 SOF0 (FF C0) - 帧起始标记
        # 如果有 FF C0，说明它是完整的，我们把它存为模板
        # 如果没有 FF C0，说明它是"残疾"的，需要移植模板
        
        has_header = (b'\xff\xc0' in raw_frame) or (b'\xff\xc2' in raw_frame)
        
        final_frame_data = raw_frame
        
        if has_header:
            print(f"帧 {count}: 发现完整帧 (包含 Header)")
            if sos_index != -1:
                # 保存 Header 模板：从开头到 SOS 标记之前的数据
                master_header = raw_frame[:sos_index]
            else:
                # 极其罕见情况：有头但没数据，忽略
                pass
        else:
            # 这是一个"残疾"帧，必须有模板才能修复
            if master_header:
                # 移植手术：
                # 新帧 = 模板 Header + (当前帧去除旧的 FF D8 后的数据)
                # 注意：raw_frame 也是以 FF D8 开头的，master_header 也是
                # 所以要去掉 raw_frame 的前 2 个字节
                
                # 有些流可能直接从 SOS 开始，有些可能带了 FF D8 但没中间的表
                # 简单处理：保留 Header 模板，拼接当前帧 SOS 之后的数据
                if sos_index != -1:
                     # 如果能找到 SOS，就把 SOS 及之后的数据拼接到模板后
                     scan_data = raw_frame[sos_index:]
                     final_frame_data = master_header + scan_data
                else:
                    # 如果连 SOS 都找不到，可能结构更复杂，尝试直接拼接去头数据
                    final_frame_data = master_header + raw_frame[2:]
            else:
                print(f"帧 {count}: 警告 - 发现不完整帧，但尚未捕获到 Header 模板，跳过。")
                final_frame_data = None # 无法修复

        # 4. 写入文件 - 添加视频名前缀
        if final_frame_data and len(final_frame_data) > 0:
            filename = os.path.join(output_dir, f"{video_name}_frame_{count:05d}.jpg")
            with open(filename, 'wb') as out_f:
                out_f.write(final_frame_data)
            count += 1
        
        start_pos = end_index + 2

    print(f"提取并修复完成！共处理 {count} 帧。")
    
    # 5. 调用 FFmpeg 合成
    if count > 0:
        cmd = [
            'ffmpeg', '-y',
            '-r', '15',  # 假设帧率 15，如果不正常可以改 10 或 12
            '-i', os.path.join(output_dir, f'{video_name}_frame_%05d.jpg'),
            '-c:v', 'libx264',
            '-pix_fmt', 'yuv420p',
            output_video
        ]
        print(f"开始合成视频：{output_video}")
        subprocess.run(cmd)
    else:
        print(f"未提取到有效帧。")

def merge_video_audio(mjp_frames_dir, am4_file, output_file, video_name):
    temp_wav = "temp_audio.wav"
    
    # 1. 从 AM4 中提取音频 (转为 WAV 以便 Python 读取时长)
    # AM4 的音频通常是 ADPCM，强制转为 pcm_s16le 确保兼容性
    print(f"正在从 {am4_file} 提取音频...")
    cmd_extract_audio = [
        'ffmpeg', '-y',
        '-i', am4_file,
        '-vn',                 # 去掉视频流
        '-acodec', 'pcm_s16le',# 转码为标准 PCM 音频
        temp_wav
    ]
    
    # 执行提取，如果失败尝试强制指定 AMV 格式
    result = subprocess.run(cmd_extract_audio, stderr=subprocess.PIPE)
    if result.returncode != 0:
        print("直接提取失败，尝试强制指定 amv 格式...")
        cmd_extract_audio.insert(1, '-f')
        cmd_extract_audio.insert(2, 'amv')
        subprocess.run(cmd_extract_audio, check=True)

    # 2. 获取音频精确时长
    audio_duration = 0
    with contextlib.closing(wave.open(temp_wav, 'r')) as f:
        frames = f.getnframes()
        rate = f.getframerate()
        audio_duration = frames / rate
        print(f"音频时长：{audio_duration:.2f} 秒")

    # 3. 统计视频帧数 (依赖上一步生成的图片文件夹)
    # 过滤出带视频名前缀的 .jpg 文件，避免计数错误
    jpg_files = [f for f in os.listdir(mjp_frames_dir) if f.endswith('.jpg') and f.startswith(video_name)]
    video_frame_count = len(jpg_files)
    print(f"视频总帧数：{video_frame_count} 帧")

    if video_frame_count == 0:
        print("错误：找不到视频帧图片，请确认帧文件夹存在！")
        return

    # 4. 计算完美同步的 FPS (帧率)
    # 核心公式：帧率 = 总帧数 / 总时长
    # 稍微保留一点小数精度，FFmpeg 支持非整数帧率
    exact_fps = video_frame_count / audio_duration
    print(f"计算出的完美同步帧率：{exact_fps:.4f} fps")

    # 5. 最终合并
    # 使用 -r 指定输入帧率，让图片流的时间长度刚好等于音频长度
    print(f"正在合并视频与音频，生成：{output_file} ...")
    cmd_merge = [
        'ffmpeg', '-y',
        '-r', str(exact_fps),      # 设定读取图片的速率
        '-i', os.path.join(mjp_frames_dir, f'{video_name}_frame_%05d.jpg'),
        '-i', temp_wav,            # 输入音频
        '-c:v', 'libx264',         # 视频编码 H.264
        '-pix_fmt', 'yuv420p',     # 像素格式，确保兼容性
        '-c:a', 'aac',             # 音频编码 AAC
        '-b:a', '128k',            # 音频码率
        '-shortest',               # 以最短的流为准（通常防止尾部静音）
        output_file
    ]
    
    subprocess.run(cmd_merge)
    
    # 清理临时文件
    if os.path.exists(temp_wav):
        os.remove(temp_wav)
        
    print(f"\n成功！最终文件已保存为：{output_file}")
    print(f"如果画面播放速度看起来不正常，请检查 AM4 文件是否包含了完整的音频。")

def process_video_pair(mjp_file, am4_file, output_base_dir):
    """处理一对 MJP 和 AM4 文件"""
    # 获取视频名（不含扩展名）
    video_name = Path(mjp_file).stem
    
    print(f"\n{'='*60}")
    print(f"🎬 开始处理：《{video_name}》")
    print(f"{'='*60}")
    print(f"📄 MJP 文件：{Path(mjp_file).name}")
    print(f"🔊 AM4 文件：{Path(am4_file).name}")
    
    # 创建输出目录
    output_dir = output_base_dir / video_name
    frames_dir = output_dir / 'frames'
    output_mp4 = output_dir / f'{video_name}_temp.mp4'
    output_final = output_dir / f'{video_name}.mp4'
    
    if not os.path.exists(output_dir):
        os.makedirs(output_dir)
    
    # 步骤 1: 从 MJP 提取并修复帧
    print(f"\n📸 步骤 1: 从 MJP 文件提取帧...")
    fix_and_convert_mjp(mjp_file, frames_dir, output_mp4, video_name)
    
    # 步骤 2: 合并视频帧和 AM4 音频
    print(f"\n🎞️  步骤 2: 合并视频与音频...")
    if os.path.exists(am4_file) and os.path.exists(frames_dir):
        merge_video_audio(frames_dir, am4_file, output_final, video_name)
        print(f"\n✨ 《{video_name}》处理完成！")
        print(f"📹 最终文件：{output_final}")
    else:
        print(f"\n❌ 错误：缺少必要文件！")
        print(f"   - AM4 文件存在：{os.path.exists(am4_file)}")
        print(f"   - 帧文件夹存在：{os.path.exists(frames_dir)}")
        return False
    
    # 清理临时文件
    if os.path.exists(output_mp4):
        os.remove(output_mp4)
    
    return True

if __name__ == '__main__':
    # 创建输出根目录
    if not os.path.exists(output_base_dir):
        os.makedirs(output_base_dir)
    
    print(f"MJP-AM4 批量转换器")
    print(f"MJP 输入目录：{os.path.abspath(mjp_input_dir)}")
    print(f"AM4 输入目录：{os.path.abspath(am4_input_dir)}")
    print(f"输出目录：{output_base_dir}")
    print(f"{'='*60}")
    
    # 查找所有 MJP 文件
    mjp_files = []
    for file in os.listdir(mjp_input_dir):
        if file.lower().endswith('.mjp'):
            mjp_files.append(file)
    
    if not mjp_files:
        print(f"❌ 在目录 {mjp_input_dir} 中未找到任何 .mjp 文件")
        exit(1)
    
    print(f"📋 找到 {len(mjp_files)} 个 MJP 文件")
    print(f"📂 输出目录：{output_base_dir}")
    
    # 批量处理
    success_count = 0
    skip_count = 0
    skipped_files = []  # 记录被跳过的文件名
    
    for mjp_file in mjp_files:
        # 获取对应的 AM4 文件名
        video_name = Path(mjp_file).stem
        am4_file = os.path.join(am4_input_dir, f"{video_name}.am4")
        
        # 检查是否存在对应的 AM4 文件
        if not os.path.exists(am4_file):
            print(f"\n⚠️  跳过：{video_name}")
            print(f"   原因：未找到对应的 AM4 文件 ({am4_file})")
            skip_count += 1
            skipped_files.append(f"{video_name}.mjp (缺少 {video_name}.am4)")
            continue
        
        # 处理视频对
        print(f"\n🔄 正在处理：{video_name}...")
        if process_video_pair(
            os.path.join(mjp_input_dir, mjp_file),
            am4_file,
            output_base_dir
        ):
            success_count += 1
    
    # 输出统计信息
    print(f"\n{'='*60}")
    print(f"批量处理完成！")
    print(f"{'='*60}")
    print(f"✅ 成功处理：{success_count} 个视频")
    if skip_count > 0:
        print(f"⚠️  已跳过：{skip_count} 个视频（缺少对应的 AM4 文件）")
        print(f"\n详细列表:")
        for i, file_info in enumerate(skipped_files, 1):
            print(f"  {i}. {file_info}")
    print(f"📁 输出位置：{output_base_dir}")
    print(f"{'='*60}")