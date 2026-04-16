from flask import Flask, request, jsonify, send_file
from flask_cors import CORS
import yt_dlp
from yt_dlp.utils import DownloadError
import subprocess
import zipfile
import re
import urllib.request
import shutil
import os
from scenedetect import VideoManager, SceneManager
from scenedetect.detectors import ContentDetector
from pathlib import Path
from datetime import datetime

app = Flask(__name__)
CORS(app)

# Directory paths
BASE_DIR = Path(__file__).parent
DOWNLOADS_DIR = BASE_DIR / 'downloads'
CLIPS_DIR = BASE_DIR / 'clips'
ZIPS_DIR = BASE_DIR / 'zips'

# TIKTOK_DIR is optional - only use if environment variable is set or if local path exists
TIKTOK_DIR = None
tiktok_dir_path = os.environ.get('TIKTOK_DIR')
if tiktok_dir_path:
    TIKTOK_DIR = Path(tiktok_dir_path)
else:
    # Try local development path
    local_tiktok_dir = Path.home() / 'Documents' / 'tiktok'
    if local_tiktok_dir.parent.exists():
        TIKTOK_DIR = local_tiktok_dir

# Ensure directories exist
DOWNLOADS_DIR.mkdir(exist_ok=True)
CLIPS_DIR.mkdir(exist_ok=True)
ZIPS_DIR.mkdir(exist_ok=True)

# Only create TIKTOK_DIR if it's set and parent directory exists
if TIKTOK_DIR and TIKTOK_DIR.parent.exists():
    try:
        TIKTOK_DIR.mkdir(exist_ok=True)
    except Exception as e:
        print(f"Warning: Could not create TIKTOK_DIR at {TIKTOK_DIR}: {e}")
        TIKTOK_DIR = None

def extract_video_id(url):
    """Extract video ID from YouTube URL"""
    patterns = [
        r'(?:youtube\.com\/watch\?v=|youtu\.be\/)([^&\n?#]+)',
        r'youtube\.com\/embed\/([^&\n?#]+)',
        r'youtube\.com\/shorts\/([^&\n?#]+)',
    ]
    for pattern in patterns:
        match = re.search(pattern, url)
        if match:
            return match.group(1)
    return None

def time_to_seconds(time_str):
    """Convert HH:MM:SS or MM:SS to seconds"""
    try:
        parts = time_str.split(':')
        if len(parts) == 3:
            hours, minutes, seconds = map(int, parts)
            return hours * 3600 + minutes * 60 + seconds
        elif len(parts) == 2:
            minutes, seconds = map(int, parts)
            return minutes * 60 + seconds
        else:
            return int(time_str)
    except (ValueError, AttributeError):
        raise ValueError(f"Invalid time format: {time_str}")

def seconds_to_time(seconds):
    """Convert seconds to HH:MM:SS or MM:SS"""
    hrs = int(seconds // 3600)
    mins = int((seconds % 3600) // 60)
    secs = int(seconds % 60)
    if hrs > 0:
        return f"{hrs:02d}:{mins:02d}:{secs:02d}"
    return f"{mins:02d}:{secs:02d}"

def detect_scenes(video_path):
    """Detect scene changes in video"""
    scene_list = []
    try:
        video_manager = VideoManager([str(video_path)])
        scene_manager = SceneManager()
        scene_manager.add_detector(ContentDetector(threshold=30.0))
        video_manager.set_duration()
        video_manager.start()
        scene_manager.detect_scenes(frame_source=video_manager, show_progress=False)
        scene_list = scene_manager.get_scene_list()
        video_manager.release()
    except Exception as e:
        print(f"Scene detection error: {e}")
        try:
            if 'video_manager' in locals():
                video_manager.release()
        except:
            pass
    return scene_list

def extract_transcript(video_url):
    """Extract transcript/subtitles from video"""
    transcript_data = []
    try:
        ydl_opts = {
            'writesubtitles': True,
            'writeautomaticsub': True,
            'subtitleslangs': ['en'],
            'skip_download': True,
            'quiet': True,
        }
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(video_url, download=False)
            if 'subtitles' in info or 'automatic_captions' in info:
                subs = info.get('subtitles', {}) or info.get('automatic_captions', {})
                if 'en' in subs:
                    sub_url = subs['en'][0]['url']
                    try:
                        with urllib.request.urlopen(sub_url, timeout=10) as response:
                            subtitle_text = response.read().decode('utf-8')
                            transcript_data = parse_subtitles(subtitle_text)
                    except:
                        pass
    except Exception as e:
        print(f"Transcript extraction error: {e}")
    return transcript_data

def parse_subtitles(subtitle_text):
    """Parse subtitle text into timestamped segments"""
    segments = []
    try:
        if subtitle_text.startswith('WEBVTT') or '-->' in subtitle_text:
            lines = subtitle_text.split('\n')
            current_start = None
            current_text = []
            for line in lines:
                if '-->' in line:
                    if current_start is not None and current_text:
                        segments.append({
                            'start': current_start,
                            'text': ' '.join(current_text)
                        })
                    times = line.split('-->')
                    if len(times) == 2:
                        current_start = parse_subtitle_time(times[0].strip())
                        current_text = []
                elif line.strip() and current_start is not None:
                    current_text.append(line.strip())
            if current_start is not None and current_text:
                segments.append({
                    'start': current_start,
                    'text': ' '.join(current_text)
                })
    except Exception as e:
        print(f"Subtitle parsing error: {e}")
    return segments

def parse_subtitle_time(time_str):
    """Parse subtitle timestamp to seconds"""
    try:
        parts = time_str.replace(',', '.').split(':')
        if len(parts) == 3:
            return float(parts[0]) * 3600 + float(parts[1]) * 60 + float(parts[2])
    except:
        pass
    return 0

def analyze_audio(video_path, start_time, end_time):
    """Analyze audio segment for activity"""
    try:
        duration = end_time - start_time
        result = subprocess.run(
            [
                'ffprobe', '-v', 'error',
                '-select_streams', 'a:0',
                '-show_entries', 'stream=codec_name',
                '-of', 'json',
                '-ss', str(start_time),
                '-t', str(duration),
                str(video_path)
            ],
            capture_output=True,
            text=True,
            timeout=5
        )
        audio_activity = 0.5
        try:
            result_vol = subprocess.run(
                [
                    'ffmpeg', '-i', str(video_path),
                    '-ss', str(start_time),
                    '-t', str(duration),
                    '-af', 'volumedetect',
                    '-f', 'null',
                    '-'
                ],
                capture_output=True,
                text=True,
                timeout=5
            )
            if 'mean_volume' in result_vol.stderr:
                for line in result_vol.stderr.split('\n'):
                    if 'mean_volume' in line:
                        vol = float(re.search(r'mean_volume: ([\d.-]+)', line).group(1))
                        audio_activity = max(0, min(1, (vol + 30) / 30))
        except:
            pass
        return audio_activity
    except:
        return 0.5

def score_segment(start_time, end_time, transcript_segments, audio_score, scene_score):
    """Score a segment based on multiple factors"""
    duration = end_time - start_time
    if duration < 5 or duration > 30:
        return 0
    
    score = 0.3
    
    transcript_score = 0
    keyword_density = 0
    if transcript_segments:
        segment_text = []
        for seg in transcript_segments:
            if start_time <= seg['start'] < end_time:
                segment_text.append(seg.get('text', ''))
        if segment_text:
            text = ' '.join(segment_text).lower()
            words = text.split()
            if len(words) > 0:
                keyword_density = len([w for w in words if len(w) > 4]) / len(words)
                transcript_score = min(1.0, keyword_density * 2)
    
    score += transcript_score * 0.4
    score += audio_score * 0.2
    score += scene_score * 0.1
    
    return score

def _ffprobe_duration(video_path):
    try:
        result = subprocess.run(
            ['ffprobe', '-v', 'error', '-show_entries', 'format=duration',
             '-of', 'default=noprint_wrappers=1:nokey=1', str(video_path)],
            capture_output=True,
            text=True,
            check=True,
        )
        return float(result.stdout.strip())
    except (subprocess.CalledProcessError, ValueError, FileNotFoundError):
        return 0.0

def ensure_video_file(video_url):
    """
    Ensure DOWNLOADS_DIR/{video_id}.mp4 exists; download if needed.
    Returns (video_id, video_file Path, duration_seconds).
    """
    video_id = extract_video_id(video_url)
    if not video_id:
        raise ValueError('Invalid YouTube URL')

    video_file = DOWNLOADS_DIR / f'{video_id}.mp4'
    if video_file.exists():
        return video_id, video_file, _ffprobe_duration(video_file), 'Unknown'

    ydl_opts = {
        'format': 'bestvideo[ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]/best',
        'outtmpl': str(DOWNLOADS_DIR / f'{video_id}.%(ext)s'),
        'quiet': False,
        'no_warnings': False,
        'user_agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
        'referer': 'https://www.youtube.com/',
        'extractor_args': {
            'youtube': {
                'player_client': ['android', 'web'],
            }
        },
        'http_headers': {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
            'Accept-Language': 'en-us,en;q=0.5',
            'Accept-Encoding': 'gzip, deflate',
            'Connection': 'keep-alive',
        },
    }

    downloaded_file = None
    duration = 0
    title = 'Unknown'

    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(video_url, download=True)
            duration = float(info.get('duration') or 0)
            title = info.get('title') or 'Unknown'

            if 'requested_downloads' in info and len(info['requested_downloads']) > 0:
                downloaded_file = Path(info['requested_downloads'][0].get('filepath', ''))
            elif '_filename' in info:
                downloaded_file = Path(info['_filename'])
            else:
                for ext in ['mp4', 'webm', 'mkv', 'm4a']:
                    potential_file = DOWNLOADS_DIR / f'{video_id}.{ext}'
                    if potential_file.exists():
                        downloaded_file = potential_file
                        break
            if not downloaded_file or not downloaded_file.exists():
                for file in DOWNLOADS_DIR.glob(f'{video_id}.*'):
                    if file.is_file():
                        downloaded_file = file
                        break
            if downloaded_file and downloaded_file.exists() and downloaded_file.suffix != '.mp4':
                output_file = DOWNLOADS_DIR / f'{video_id}.mp4'
                subprocess.run(
                    ['ffmpeg', '-i', str(downloaded_file), '-c', 'copy', str(output_file)],
                    check=True,
                    capture_output=True,
                    timeout=300,
                )
                downloaded_file.unlink()
                downloaded_file = output_file
    except (DownloadError, Exception) as e:
        raise RuntimeError(str(e)) from e

    if not downloaded_file or not downloaded_file.exists():
        raise RuntimeError('Download finished but file not found')

    return video_id, downloaded_file, duration, title

def detect_clips_for_video(video_file: Path, video_url: str):
    """Same logic as /api/auto_extract_clips — returns list of {start, end, score}."""
    scene_list = detect_scenes(video_file)
    transcript_segments = extract_transcript(video_url) if video_url else []

    detected_clips = []

    if not scene_list:
        try:
            duration = _ffprobe_duration(video_file)
            segment_length = 15
            for start in range(0, int(duration), segment_length):
                end = min(start + segment_length, duration)
                if end - start >= 5:
                    detected_clips.append({
                        'start': seconds_to_time(start),
                        'end': seconds_to_time(end),
                        'score': 0.5
                    })
        except Exception:
            pass
    else:
        for i, (start_time, end_time) in enumerate(scene_list):
            start_sec = start_time.get_seconds()
            end_sec = end_time.get_seconds() if end_time else start_sec + 30
            duration = end_sec - start_sec

            if duration > 30:
                segments = int(duration / 30) + 1
                segment_duration = duration / segments
                for j in range(segments):
                    seg_start = start_sec + (j * segment_duration)
                    seg_end = min(seg_start + segment_duration, end_sec)
                    if seg_end - seg_start >= 5:
                        audio_score = analyze_audio(video_file, seg_start, seg_end)
                        scene_score = 1.0 if j == 0 else 0.5
                        score = score_segment(seg_start, seg_end, transcript_segments, audio_score, scene_score)
                        if score > 0.3:
                            detected_clips.append({
                                'start': seconds_to_time(seg_start),
                                'end': seconds_to_time(seg_end),
                                'score': round(score, 2)
                            })
            elif duration >= 5:
                audio_score = analyze_audio(video_file, start_sec, end_sec)
                score = score_segment(start_sec, end_sec, transcript_segments, audio_score, 1.0)
                if score > 0.3:
                    detected_clips.append({
                        'start': seconds_to_time(start_sec),
                        'end': seconds_to_time(end_sec),
                        'score': round(score, 2)
                    })

    detected_clips.sort(key=lambda x: x['score'], reverse=True)
    max_clips = 100
    total_detected = len(detected_clips)
    if len(detected_clips) > max_clips:
        detected_clips = detected_clips[:max_clips]

    return detected_clips, total_detected

def _valid_youtube_video_id(video_id: str) -> bool:
    if not video_id or len(video_id) != 11:
        return False
    return bool(re.match(r'^[a-zA-Z0-9_-]{11}$', video_id))

@app.route('/api/download_video', methods=['POST'])
def download_video():
    try:
        data = request.get_json()
        video_url = data.get('url')

        if not video_url:
            return jsonify({'error': 'No URL provided'}), 400

        try:
            video_id, _video_file, duration, title = ensure_video_file(video_url)
        except ValueError as e:
            return jsonify({'error': str(e)}), 400
        except RuntimeError as e:
            error_msg = str(e)
            if '403' in error_msg or 'Forbidden' in error_msg:
                return jsonify({
                    'error': 'YouTube blocked the download (403 Forbidden). Try updating yt-dlp: pip install --upgrade yt-dlp'
                }), 403
            return jsonify({'error': f'Failed to download video: {error_msg}'}), 500

        return jsonify({
            'success': True,
            'video_id': video_id,
            'duration': duration,
            'title': title,
            'message': 'Video downloaded successfully',
        }), 200

    except Exception as e:
        return jsonify({'error': f'Failed to process video URL: {str(e)}'}), 500

@app.route('/api/cut_clips', methods=['POST'])
def cut_clips():
    try:
        data = request.get_json()
        video_id = data.get('video_id')
        clips = data.get('clips', [])
        
        if not video_id:
            return jsonify({'error': 'No video_id provided'}), 400
        
        if not clips:
            return jsonify({'error': 'No clips provided'}), 400
        
        video_file = DOWNLOADS_DIR / f'{video_id}.mp4'
        if not video_file.exists():
            return jsonify({'error': 'Video not found. Please download the video first.'}), 404

        video_clip_dir = CLIPS_DIR / video_id
        video_clip_dir.mkdir(parents=True, exist_ok=True)
        for file in video_clip_dir.glob('*'):
            if file.is_file():
                file.unlink()

        clip_files = []
        for i, clip in enumerate(clips):
            start_time = clip.get('start')
            end_time = clip.get('end')
            
            if not start_time or not end_time:
                continue
            
            start_seconds = time_to_seconds(start_time)
            end_seconds = time_to_seconds(end_time)
            duration = end_seconds - start_seconds
            
            if duration <= 0:
                continue
            
            clip_filename = f'{video_id}_clip_{i+1}_{start_time.replace(":", "-")}_to_{end_time.replace(":", "-")}.mp4'
            clip_path = video_clip_dir / clip_filename
            
            try:
                subprocess.run(
                    [
                        'ffmpeg', '-i', str(video_file),
                        '-ss', str(start_seconds),
                        '-t', str(duration),
                        '-c', 'copy',
                        '-avoid_negative_ts', 'make_zero',
                        str(clip_path)
                    ],
                    check=True,
                    capture_output=True
                )
                
                if clip_path.exists():
                    clip_files.append(clip_path)
            except subprocess.CalledProcessError as e:
                print(f"Error cutting clip {i+1}: {e.stderr}")
                continue
        
        if not clip_files:
            return jsonify({'error': 'Failed to create any clips'}), 500
        
        # Copy clips to tiktok folder BEFORE zipping (only if TIKTOK_DIR is available)
        tiktok_clips = []
        if TIKTOK_DIR and TIKTOK_DIR.exists():
            for clip_file in clip_files:
                if not clip_file.exists():
                    print(f"Warning: Clip file {clip_file} does not exist")
                    continue
                tiktok_clip_path = TIKTOK_DIR / clip_file.name
                try:
                    shutil.copy2(clip_file, tiktok_clip_path)
                    if tiktok_clip_path.exists():
                        tiktok_clips.append(str(tiktok_clip_path))
                        print(f"Copied {clip_file.name} to {TIKTOK_DIR}")
                    else:
                        print(f"Error: Copy failed - {tiktok_clip_path} does not exist after copy")
                except Exception as e:
                    print(f"Error copying {clip_file.name} to tiktok folder: {e}")
                    import traceback
                    traceback.print_exc()
        else:
            print("TIKTOK_DIR not available, skipping local copy (clips will only be in ZIP)")
        
        zip_filename = f'{video_id}_clips_{datetime.now().strftime("%Y%m%d_%H%M%S")}.zip'
        zip_path = ZIPS_DIR / zip_filename
        
        with zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_DEFLATED) as zipf:
            for clip_file in clip_files:
                if clip_file.exists():
                    zipf.write(clip_file, clip_file.name)
                    clip_file.unlink()
        
        if TIKTOK_DIR:
            print(f"Saved {len(tiktok_clips)}/{len(clip_files)} clips to {TIKTOK_DIR}")
        else:
            print(f"Created {len(clip_files)} clips (ZIP only, TIKTOK_DIR not configured)")
        
        return send_file(
            zip_path,
            mimetype='application/zip',
            as_attachment=True,
            download_name=zip_filename
        )
        
    except Exception as e:
        return jsonify({'error': f'Failed to create clips: {str(e)}'}), 500

@app.route('/api/auto_extract_clips', methods=['POST'])
def auto_extract_clips():
    try:
        data = request.get_json()
        video_id = data.get('video_id')
        video_url = data.get('video_url')
        
        if not video_id:
            return jsonify({'error': 'No video_id provided'}), 400
        
        video_file = DOWNLOADS_DIR / f'{video_id}.mp4'
        if not video_file.exists():
            return jsonify({'error': 'Video not found. Please download the video first.'}), 404
        
        print(f"Starting auto extraction for {video_id}")

        detected_clips, total_detected = detect_clips_for_video(video_file, video_url or '')
        max_clips = 100

        return jsonify({
            'success': True,
            'clips': detected_clips,
            'count': len(detected_clips),
            'total_detected': total_detected,
            'limited': total_detected > max_clips
        }), 200
        
    except Exception as e:
        return jsonify({'error': f'Failed to auto-extract clips: {str(e)}'}), 500

@app.route('/api/generate_clips', methods=['POST'])
def generate_clips():
    """Requires an existing file at downloads/{video_id}.mp4 — run POST /api/download_video first."""
    try:
        data = request.get_json() or {}
        video_id = data.get('video_id')
        if not video_id:
            return jsonify({'error': 'No video_id provided. Download the video first (POST /api/download_video).'}), 400
        if not _valid_youtube_video_id(video_id):
            return jsonify({'error': 'Invalid video_id'}), 400

        video_file = DOWNLOADS_DIR / f'{video_id}.mp4'
        if not video_file.is_file():
            return jsonify({
                'error': 'Video file not on the server. Download it first (yt-dlp via /api/download_video).',
            }), 404

        duration = _ffprobe_duration(video_file)
        title = data.get('title') or 'Unknown'
        # Transcript scoring uses a watch URL — prefer the page URL if the client saved it.
        video_url = data.get('url') or f'https://www.youtube.com/watch?v={video_id}'

        detected, total_detected = detect_clips_for_video(video_file, video_url)
        if not detected:
            return jsonify({
                'success': False,
                'error': 'No clips could be detected for this video. Try a different video.',
            }), 400

        out_dir = CLIPS_DIR / video_id
        out_dir.mkdir(parents=True, exist_ok=True)
        for old in out_dir.glob('clip_*.mp4'):
            old.unlink()

        results = []
        for clip in detected:
            start_time = clip['start']
            end_time = clip['end']
            start_seconds = time_to_seconds(start_time)
            end_seconds = time_to_seconds(end_time)
            dur = end_seconds - start_seconds
            if dur <= 0:
                continue
            filename = f'clip_{len(results)+1:03d}.mp4'
            clip_path = out_dir / filename
            try:
                subprocess.run(
                    [
                        'ffmpeg', '-i', str(video_file),
                        '-ss', str(start_seconds),
                        '-t', str(dur),
                        '-c', 'copy',
                        '-avoid_negative_ts', 'make_zero',
                        str(clip_path),
                    ],
                    check=True,
                    capture_output=True,
                )
            except subprocess.CalledProcessError as e:
                print(f"ffmpeg failed for {filename}: {e.stderr}")
                continue
            if not clip_path.exists():
                continue
            results.append({
                'index': len(results),
                'start': start_time,
                'end': end_time,
                'filename': filename,
                'score': clip.get('score'),
            })

        if not results:
            return jsonify({
                'success': False,
                'error': 'Clip files could not be created. Check server logs.',
            }), 500

        if TIKTOK_DIR and TIKTOK_DIR.exists():
            for item in results:
                src = out_dir / item['filename']
                if src.exists():
                    try:
                        dest = TIKTOK_DIR / f'{video_id}_{item["filename"]}'
                        shutil.copy2(src, dest)
                    except Exception as e:
                        print(f"TikTok copy failed for {item['filename']}: {e}")

        return jsonify({
            'success': True,
            'video_id': video_id,
            'title': title,
            'duration': duration,
            'clips': results,
            'total_detected': total_detected,
        }), 200

    except Exception as e:
        return jsonify({'error': f'Failed to generate clips: {str(e)}'}), 500

@app.route('/api/clip_download/<video_id>/<filename>', methods=['GET'])
def clip_download(video_id, filename):
    if not _valid_youtube_video_id(video_id):
        return jsonify({'error': 'Invalid video id'}), 400
    if not re.match(r'^clip_\d{3}\.mp4$', filename):
        return jsonify({'error': 'Invalid clip name'}), 400
    path = CLIPS_DIR / video_id / filename
    if not path.is_file():
        return jsonify({'error': 'Clip not found'}), 404
    return send_file(path, mimetype='video/mp4', as_attachment=True, download_name=filename)

@app.route('/api/clips_zip/<video_id>', methods=['GET'])
def clips_zip_download(video_id):
    if not _valid_youtube_video_id(video_id):
        return jsonify({'error': 'Invalid video id'}), 400
    folder = CLIPS_DIR / video_id
    if not folder.is_dir():
        return jsonify({'error': 'No clips for this video'}), 404
    mp4s = sorted(folder.glob('clip_*.mp4'))
    if not mp4s:
        return jsonify({'error': 'No clip files'}), 404
    zip_filename = f'{video_id}_clips.zip'
    zip_path = ZIPS_DIR / zip_filename
    with zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_DEFLATED) as zf:
        for p in mp4s:
            zf.write(p, p.name)
    return send_file(
        zip_path,
        mimetype='application/zip',
        as_attachment=True,
        download_name=zip_filename,
    )

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=4999, debug=True)
