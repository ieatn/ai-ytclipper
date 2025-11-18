from flask import Flask, request, jsonify, send_file
from flask_cors import CORS
import yt_dlp
from yt_dlp import YoutubeDL
from yt_dlp.utils import DownloadError
import subprocess
import zipfile
import re
from pathlib import Path
from datetime import datetime

app = Flask(__name__)
CORS(app)

# Directory paths
BASE_DIR = Path(__file__).parent
DOWNLOADS_DIR = BASE_DIR / 'downloads'
CLIPS_DIR = BASE_DIR / 'clips'
ZIPS_DIR = BASE_DIR / 'zips'

# Ensure directories exist
DOWNLOADS_DIR.mkdir(exist_ok=True)
CLIPS_DIR.mkdir(exist_ok=True)
ZIPS_DIR.mkdir(exist_ok=True)

def extract_video_id(url):
    """Extract video ID from YouTube URL"""
    patterns = [
        r'(?:youtube\.com\/watch\?v=|youtu\.be\/)([^&\n?#]+)',
        r'youtube\.com\/embed\/([^&\n?#]+)'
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

@app.route('/')
def hello_world():
    return 'Hello, World!'

@app.route('/api/download_video', methods=['POST'])
def download_video():
    try:
        data = request.get_json()
        video_url = data.get('url')
        
        if not video_url:
            return jsonify({'error': 'No URL provided'}), 400
        
        video_id = extract_video_id(video_url)
        if not video_id:
            return jsonify({'error': 'Invalid YouTube URL'}), 400
        
        # Check if video already downloaded
        video_file = DOWNLOADS_DIR / f'{video_id}.mp4'
        if video_file.exists():
            # Get video duration using ffprobe
            try:
                result = subprocess.run(
                    ['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'default=noprint_wrappers=1:nokey=1', str(video_file)],
                    capture_output=True,
                    text=True,
                    check=True
                )
                duration = float(result.stdout.strip())
            except (subprocess.CalledProcessError, ValueError, FileNotFoundError):
                duration = 0
            
            return jsonify({
                'success': True,
                'video_id': video_id,
                'duration': duration,
                'message': 'Video already downloaded'
            }), 200
        
        # Download video with yt-dlp
        # Add headers to avoid 403 errors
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
                duration = info.get('duration', 0)
                title = info.get('title', 'Unknown')
                
                # Get the actual downloaded filename from yt-dlp
                # After download, the filename is in the info dict
                if 'requested_downloads' in info and len(info['requested_downloads']) > 0:
                    downloaded_file = Path(info['requested_downloads'][0].get('filepath', ''))
                elif '_filename' in info:
                    downloaded_file = Path(info['_filename'])
                else:
                    # Fallback: search for downloaded file by video_id
                    for ext in ['mp4', 'webm', 'mkv', 'm4a']:
                        potential_file = DOWNLOADS_DIR / f'{video_id}.{ext}'
                        if potential_file.exists():
                            downloaded_file = potential_file
                            break
                
                # If still not found, search all files in downloads directory
                if not downloaded_file or not downloaded_file.exists():
                    for file in DOWNLOADS_DIR.glob(f'{video_id}.*'):
                        if file.is_file():
                            downloaded_file = file
                            break
                
                # Convert to mp4 if needed
                if downloaded_file and downloaded_file.exists() and downloaded_file.suffix != '.mp4':
                    output_file = DOWNLOADS_DIR / f'{video_id}.mp4'
                    try:
                        subprocess.run(
                            ['ffmpeg', '-i', str(downloaded_file), '-c', 'copy', str(output_file)],
                            check=True,
                            capture_output=True,
                            timeout=300
                        )
                        downloaded_file.unlink()
                        downloaded_file = output_file
                    except (subprocess.CalledProcessError, subprocess.TimeoutExpired, FileNotFoundError) as e:
                        # If conversion fails, try to use the original file
                        print(f"Warning: Could not convert to mp4: {e}")
                        # Still try to proceed with original file
                        pass
        except DownloadError as e:
            error_msg = str(e)
            if '403' in error_msg or 'Forbidden' in error_msg:
                return jsonify({
                    'error': 'YouTube blocked the download (403 Forbidden). Try updating yt-dlp: pip install --upgrade yt-dlp'
                }), 403
            return jsonify({'error': f'Download error: {error_msg}'}), 500
        except Exception as e:
            error_msg = str(e)
            if '403' in error_msg or 'Forbidden' in error_msg:
                return jsonify({
                    'error': 'YouTube blocked the download (403 Forbidden). Try updating yt-dlp: pip install --upgrade yt-dlp'
                }), 403
            return jsonify({'error': f'Failed to download video: {error_msg}'}), 500
        
        if not downloaded_file or not downloaded_file.exists():
            return jsonify({'error': 'Failed to download video: File not found after download'}), 500
        
        return jsonify({
            'success': True,
            'video_id': video_id,
            'duration': duration,
            'title': title,
            'message': 'Video downloaded successfully'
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
        
        if not clips or len(clips) == 0:
            return jsonify({'error': 'No clips provided'}), 400
        
        video_file = DOWNLOADS_DIR / f'{video_id}.mp4'
        if not video_file.exists():
            return jsonify({'error': 'Video not found. Please download the video first.'}), 404
        
        # Clear clips directory
        for file in CLIPS_DIR.glob('*'):
            if file.is_file():
                file.unlink()
        
        clip_files = []
        
        # Cut each clip
        for i, clip in enumerate(clips):
            start_time = clip.get('start')
            end_time = clip.get('end')
            
            if not start_time or not end_time:
                continue
            
            # Convert time to seconds
            start_seconds = time_to_seconds(start_time)
            end_seconds = time_to_seconds(end_time)
            duration = end_seconds - start_seconds
            
            if duration <= 0:
                continue
            
            # Generate clip filename
            clip_filename = f'{video_id}_clip_{i+1}_{start_time.replace(":", "-")}_to_{end_time.replace(":", "-")}.mp4'
            clip_path = CLIPS_DIR / clip_filename
            
            # Cut video with ffmpeg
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
        
        # Create ZIP file
        zip_filename = f'{video_id}_clips_{datetime.now().strftime("%Y%m%d_%H%M%S")}.zip'
        zip_path = ZIPS_DIR / zip_filename
        
        with zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_DEFLATED) as zipf:
            for clip_file in clip_files:
                zipf.write(clip_file, clip_file.name)
        
        # Clean up individual clip files
        for clip_file in clip_files:
            clip_file.unlink()
        
        # Return ZIP file
        return send_file(
            zip_path,
            mimetype='application/zip',
            as_attachment=True,
            download_name=zip_filename
        )
        
    except Exception as e:
        return jsonify({'error': f'Failed to create clips: {str(e)}'}), 500

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=4999, debug=True)
