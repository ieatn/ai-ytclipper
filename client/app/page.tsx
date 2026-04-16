'use client';

import { useState, useEffect, useRef } from 'react';

interface GeneratedClip {
  index: number;
  start: string;
  end: string;
  filename: string;
  score?: number;
}

declare global {
  interface Window {
    YT: any;
    onYouTubeIframeAPIReady: () => void;
  }
}

const PLACEHOLDER_YOUTUBE_URL = 'https://www.youtube.com/watch?v=aY5qAelcnoI';

export default function Home() {
  const API_URL = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:4999';

  const [videoUrl, setVideoUrl] = useState(PLACEHOLDER_YOUTUBE_URL);
  const [videoId, setVideoId] = useState('');
  const [isLoading, setIsLoading] = useState(false);
  const [isGenerating, setIsGenerating] = useState(false);
  /** Step 1: yt-dlp download on server; step 2: scene detect + ffmpeg cuts */
  const [generateStep, setGenerateStep] = useState<'download' | 'clips'>('download');
  const [error, setError] = useState('');
  const [clips, setClips] = useState<GeneratedClip[]>([]);
  const [videoTitle, setVideoTitle] = useState('');
  const playerRef = useRef<any>(null);
  const playerDivRef = useRef<HTMLDivElement>(null);

  const extractVideoId = (url: string): string | null => {
    const patterns = [
      /(?:youtube\.com\/watch\?v=|youtu\.be\/)([^&\n?#]+)/,
      /youtube\.com\/embed\/([^&\n?#]+)/,
      /youtube\.com\/shorts\/([^&\n?#]+)/,
    ];
    for (const pattern of patterns) {
      const match = url.match(pattern);
      if (match) return match[1];
    }
    return null;
  };

  useEffect(() => {
    const initPlayer = () => {
      if (window.YT && window.YT.Player && videoId && playerDivRef.current && !playerRef.current) {
        playerRef.current = new window.YT.Player(playerDivRef.current, {
          videoId,
          playerVars: {
            enablejsapi: 1,
            playsinline: 1,
          },
        });
      }
    };

    if (window.YT?.Player) {
      initPlayer();
    } else {
      window.onYouTubeIframeAPIReady = initPlayer;
      if (window.YT?.loaded) initPlayer();
    }

    return () => {
      if (playerRef.current) {
        try {
          playerRef.current.destroy();
        } catch {
          /* ignore */
        }
        playerRef.current = null;
      }
    };
  }, [videoId]);

  const handleLoadVideo = async (e: React.FormEvent) => {
    e.preventDefault();
    setError('');
    setIsLoading(true);
    setClips([]);
    setVideoTitle('');

    const id = extractVideoId(videoUrl.trim());
    if (!id) {
      setError('Enter a valid YouTube URL');
      setIsLoading(false);
      return;
    }

    setVideoId(id);
    setIsLoading(false);
  };

  const handleGenerateClips = async () => {
    if (!videoUrl.trim()) {
      setError('Enter a YouTube URL first');
      return;
    }
    setIsGenerating(true);
    setGenerateStep('download');
    setError('');
    setClips([]);

    try {
      const dlRes = await fetch(`${API_URL}/api/download_video`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ url: videoUrl.trim() }),
      });
      const dlData = await dlRes.json();

      if (!dlRes.ok || !dlData.success) {
        setError(dlData.error || 'Could not download the video');
        return;
      }

      const id = dlData.video_id as string;
      setVideoId(id);
      setVideoTitle((dlData.title as string) || '');

      setGenerateStep('clips');
      const response = await fetch(`${API_URL}/api/generate_clips`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          video_id: id,
          url: videoUrl.trim(),
          title: dlData.title,
        }),
      });

      const data = await response.json();

      if (!response.ok || !data.success) {
        setError(data.error || 'Could not generate clips');
        return;
      }

      setError('');
      if (data.video_id) {
        setVideoId(data.video_id);
      }
      setClips(data.clips || []);
      setVideoTitle(data.title || '');
    } catch (err) {
      setError('Could not reach the clip server. Is it running?');
      console.error(err);
    } finally {
      setIsGenerating(false);
    }
  };

  const clipDownloadHref = (filename: string) =>
    `${API_URL}/api/clip_download/${encodeURIComponent(videoId)}/${encodeURIComponent(filename)}`;

  const downloadAllHref = `${API_URL}/api/clips_zip/${encodeURIComponent(videoId)}`;

  return (
    <div className="min-h-screen bg-gray-50 py-8">
      <div className="max-w-3xl mx-auto px-4">
        <h1 className="text-3xl font-bold text-center text-gray-900 mb-8">
          YouTube clipper
        </h1>

        <form onSubmit={handleLoadVideo} className="bg-white rounded-lg shadow-md p-6 mb-6">
          <label htmlFor="videoUrl" className="block text-sm font-medium text-gray-700 mb-2">
            YouTube URL
          </label>
          <input
            type="url"
            id="videoUrl"
            value={videoUrl}
            onChange={(e) => setVideoUrl(e.target.value)}
            placeholder={PLACEHOLDER_YOUTUBE_URL}
            className="w-full px-3 py-2 border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-transparent"
            required
          />

          <button
            type="submit"
            disabled={isLoading}
            className="mt-4 w-full bg-blue-600 text-white py-2 px-4 rounded-md hover:bg-blue-700 focus:outline-none focus:ring-2 focus:ring-blue-500 focus:ring-offset-2 disabled:opacity-50 disabled:cursor-not-allowed"
          >
            {isLoading ? 'Loading…' : 'Load video'}
          </button>
        </form>

        {error && (
          <div className="mb-6 p-3 bg-red-100 border border-red-400 text-red-700 rounded-md text-sm">
            {error}
          </div>
        )}

        {videoId && (
          <div className="space-y-6">
            <div className="bg-white rounded-lg shadow-md p-6">
              <h2 className="text-lg font-semibold text-gray-900 mb-4">Preview</h2>
              <div className="relative w-full" style={{ paddingBottom: '56.25%' }}>
                <div ref={playerDivRef} className="absolute top-0 left-0 w-full h-full rounded-md bg-black" />
              </div>

              <button
                type="button"
                onClick={handleGenerateClips}
                disabled={isGenerating}
                className="mt-4 w-full bg-emerald-600 text-white py-3 px-4 rounded-md hover:bg-emerald-700 focus:outline-none focus:ring-2 focus:ring-emerald-500 focus:ring-offset-2 disabled:opacity-50 disabled:cursor-not-allowed font-semibold"
              >
                {isGenerating
                  ? generateStep === 'download'
                    ? 'Downloading video…'
                    : 'Detecting scenes & cutting clips…'
                  : 'Generate clips'}
              </button>
              <p className="mt-2 text-sm text-gray-500">
                Step 1: yt-dlp downloads the video on the server. Step 2: scene detection and ffmpeg cuts. This can
                take several minutes.
              </p>
            </div>

            {clips.length > 0 && (
              <div className="bg-white rounded-lg shadow-md p-6">
                <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3 mb-4">
                  <div>
                    <h2 className="text-lg font-semibold text-gray-900">Your clips</h2>
                    {videoTitle && (
                      <p className="text-sm text-gray-600 mt-1 line-clamp-2">{videoTitle}</p>
                    )}
                  </div>
                  <a
                    href={downloadAllHref}
                    download
                    className="inline-flex justify-center items-center rounded-md bg-gray-900 text-white px-4 py-2 text-sm font-medium hover:bg-gray-800"
                  >
                    Download all (ZIP)
                  </a>
                </div>

                <ul className="divide-y divide-gray-200 border border-gray-200 rounded-md overflow-hidden">
                  {clips.map((c) => (
                    <li
                      key={c.filename}
                      className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2 px-4 py-3 bg-gray-50 hover:bg-gray-100"
                    >
                      <div className="min-w-0">
                        <p className="font-mono text-sm text-gray-900">
                          {c.start} → {c.end}
                        </p>
                        <p className="text-xs text-gray-500 truncate">{c.filename}</p>
                      </div>
                      <a
                        href={clipDownloadHref(c.filename)}
                        download
                        className="shrink-0 inline-flex justify-center items-center rounded-md bg-emerald-600 text-white px-3 py-1.5 text-sm font-medium hover:bg-emerald-700"
                      >
                        Download
                      </a>
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
