# YouTube Video Clipper MVP

A full-stack application for downloading YouTube videos and creating multiple MP4 clips from selected timestamps.

## Features

- Paste YouTube URL and download video
- Select timestamps via video player clicks or manual input
- Create multiple clips from a single video
- Download all clips as a ZIP file

## Prerequisites

- Python 3.8+
- Node.js 18+
- ffmpeg (must be installed and available in PATH)

### Installing ffmpeg

**macOS:**
```bash
brew install ffmpeg
```

**Linux (Ubuntu/Debian):**
```bash
sudo apt-get update
sudo apt-get install ffmpeg
```

**Windows:**
Download from https://ffmpeg.org/download.html and add to PATH

## Setup

### Backend Setup

1. Navigate to the server directory:
```bash
cd server
```

2. Create a virtual environment (recommended):
```bash
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate
```

3. Install dependencies:
```bash
pip install -r requirements.txt
```

4. Run the Flask server:
```bash
python app.py
```

The server will run on `http://localhost:4999`

### Frontend Setup

1. Navigate to the client directory:
```bash
cd client
```

2. Install dependencies:
```bash
npm install
```

3. Run the development server:
```bash
npm run dev
```

The frontend will run on `http://localhost:3000`

## Usage

1. Open the frontend in your browser (http://localhost:3000)
2. Paste a YouTube URL and click "Load Video"
3. Click "Download Video" to download the video to the server
4. Use the video player to navigate to desired timestamps
5. Click "Set" buttons to capture current time, or manually enter timestamps (format: HH:MM:SS or MM:SS)
6. Click "Add Clip" to add the timestamp range to your clip list
7. Repeat steps 4-6 for multiple clips
8. Click "Create X Clips" to generate and download a ZIP file containing all clips

## Project Structure

```
ai-ytclipper/
├── server/
│   ├── app.py              # Flask backend
│   ├── requirements.txt    # Python dependencies
│   ├── downloads/          # Downloaded videos (gitignored)
│   ├── clips/              # Temporary clip files (gitignored)
│   └── zips/               # Generated ZIP files (gitignored)
└── client/
    ├── app/
    │   ├── page.tsx        # Main frontend component
    │   └── layout.tsx       # Root layout
    └── package.json        # Node dependencies
```

## API Endpoints

### POST `/api/download_video`
Downloads a YouTube video using yt-dlp.

**Request:**
```json
{
  "url": "https://www.youtube.com/watch?v=VIDEO_ID"
}
```

**Response:**
```json
{
  "success": true,
  "video_id": "VIDEO_ID",
  "duration": 123.45,
  "title": "Video Title"
}
```

### POST `/api/cut_clips`
Creates video clips from timestamps and returns a ZIP file.

**Request:**
```json
{
  "video_id": "VIDEO_ID",
  "clips": [
    {"start": "00:01:23", "end": "00:02:45"},
    {"start": "00:05:00", "end": "00:06:30"}
  ]
}
```

**Response:**
ZIP file download containing all clips

## Notes

- Videos are downloaded in the best available quality
- Clips are created using ffmpeg with stream copy (no re-encoding, fast)
- Downloaded videos and ZIP files are stored on the server (manual cleanup required)
- The YouTube IFrame API is used to interact with the embedded player

