'use client';

import { useState, useEffect, useRef } from 'react';

interface Clip {
  id: string;
  start: string;
  end: string;
}

declare global {
  interface Window {
    YT: any;
    onYouTubeIframeAPIReady: () => void;
  }
}

export default function Home() {
  const [videoUrl, setVideoUrl] = useState('https://www.youtube.com/watch?v=q565mC3KeW4');
  const [videoId, setVideoId] = useState('');
  const [isLoading, setIsLoading] = useState(false);
  const [isDownloading, setIsDownloading] = useState(false);
  const [isCreatingClips, setIsCreatingClips] = useState(false);
  const [error, setError] = useState('');
  const [videoDuration, setVideoDuration] = useState(0);
  const [currentTime, setCurrentTime] = useState(0);
  const [clips, setClips] = useState<Clip[]>([]);
  const [startTime, setStartTime] = useState('');
  const [endTime, setEndTime] = useState('');
  const [isDragging, setIsDragging] = useState(false);
  const [dragStart, setDragStart] = useState<number | null>(null);
  const [dragEnd, setDragEnd] = useState<number | null>(null);
  const playerRef = useRef<any>(null);
  const playerDivRef = useRef<HTMLDivElement>(null);
  const timelineRef = useRef<HTMLDivElement>(null);
  const intervalRef = useRef<NodeJS.Timeout | null>(null);

  const extractVideoId = (url: string): string | null => {
    const patterns = [
      /(?:youtube\.com\/watch\?v=|youtu\.be\/)([^&\n?#]+)/,
      /youtube\.com\/embed\/([^&\n?#]+)/
    ];
    
    for (const pattern of patterns) {
      const match = url.match(pattern);
      if (match) return match[1];
    }
    return null;
  };

  const formatTime = (seconds: number): string => {
    const hrs = Math.floor(seconds / 3600);
    const mins = Math.floor((seconds % 3600) / 60);
    const secs = Math.floor(seconds % 60);
    
    if (hrs > 0) {
      return `${hrs.toString().padStart(2, '0')}:${mins.toString().padStart(2, '0')}:${secs.toString().padStart(2, '0')}`;
    }
    return `${mins.toString().padStart(2, '0')}:${secs.toString().padStart(2, '0')}`;
  };

  const parseTime = (timeStr: string): number => {
    const parts = timeStr.split(':').map(Number);
    if (parts.length === 3) {
      return parts[0] * 3600 + parts[1] * 60 + parts[2];
    } else if (parts.length === 2) {
      return parts[0] * 60 + parts[1];
    }
    return parseFloat(timeStr) || 0;
  };

  useEffect(() => {
    // Wait for YouTube API to load
    const initPlayer = () => {
      if (window.YT && window.YT.Player && videoId && playerDivRef.current && !playerRef.current) {
        playerRef.current = new window.YT.Player(playerDivRef.current, {
          videoId: videoId,
          playerVars: {
            enablejsapi: 1,
            playsinline: 1,
          },
          events: {
            onReady: (event: any) => {
              const duration = event.target.getDuration();
              setVideoDuration(duration);
              
              // Update current time periodically
              intervalRef.current = setInterval(() => {
                if (playerRef.current) {
                  try {
                    const time = playerRef.current.getCurrentTime();
                    setCurrentTime(time);
                  } catch (e) {
                    // Ignore errors
                  }
                }
              }, 100);
            },
            onStateChange: (event: any) => {
              // Update time when video state changes
              if (playerRef.current) {
                try {
                  const time = playerRef.current.getCurrentTime();
                  setCurrentTime(time);
                } catch (e) {
                  // Ignore errors
                }
              }
            }
          }
        });
      }
    };

    if (window.YT && window.YT.Player) {
      initPlayer();
    } else {
      // Set up callback for when API loads
      window.onYouTubeIframeAPIReady = initPlayer;
      // If API is already loaded but callback wasn't called
      if (window.YT && window.YT.loaded) {
        initPlayer();
      }
    }

    return () => {
      if (intervalRef.current) {
        clearInterval(intervalRef.current);
      }
      if (playerRef.current) {
        try {
          playerRef.current.destroy();
        } catch (e) {
          // Ignore errors
        }
        playerRef.current = null;
      }
    };
  }, [videoId]);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError('');
    setIsLoading(true);

    const id = extractVideoId(videoUrl);
    if (!id) {
      setError('Please enter a valid YouTube URL');
      setIsLoading(false);
      return;
    }

    setVideoId(id);
    setClips([]);
    setStartTime('');
    setEndTime('');
    setIsLoading(false);
  };

  const handleDownload = async () => {
    setIsDownloading(true);
    setError('');

    try {
      const response = await fetch('http://localhost:4999/api/download_video', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({ url: videoUrl }),
      });

      const data = await response.json();

      if (response.ok && data.success) {
        setVideoDuration(data.duration);
        alert('Video downloaded successfully!');
      } else {
        setError(data.error || 'Failed to download video');
      }
    } catch (error) {
      setError('Failed to connect to server');
      console.error('Error:', error);
    } finally {
      setIsDownloading(false);
    }
  };

  const handleSetStartTime = () => {
    setStartTime(formatTime(currentTime));
  };

  const handleSetEndTime = () => {
    setEndTime(formatTime(currentTime));
  };

  const seekToTime = (seconds: number) => {
    if (playerRef.current) {
      try {
        playerRef.current.seekTo(seconds, true);
      } catch (e) {
        console.error('Error seeking:', e);
      }
    }
  };

  const handleTimelineClick = (e: React.MouseEvent<HTMLDivElement>) => {
    if (!timelineRef.current || !videoDuration) return;
    
    const rect = timelineRef.current.getBoundingClientRect();
    const x = e.clientX - rect.left;
    const percentage = Math.max(0, Math.min(1, x / rect.width));
    const seconds = percentage * videoDuration;
    
    seekToTime(seconds);
  };

  const handleTimelineMouseDown = (e: React.MouseEvent<HTMLDivElement>) => {
    if (!timelineRef.current || !videoDuration) return;
    
    setIsDragging(true);
    const rect = timelineRef.current.getBoundingClientRect();
    const x = e.clientX - rect.left;
    const percentage = Math.max(0, Math.min(1, x / rect.width));
    const seconds = percentage * videoDuration;
    
    setDragStart(seconds);
    setDragEnd(seconds);
    seekToTime(seconds);
  };

  const handleTimelineMouseMove = (e: React.MouseEvent<HTMLDivElement>) => {
    if (!isDragging || !timelineRef.current || !videoDuration || dragStart === null) return;
    
    const rect = timelineRef.current.getBoundingClientRect();
    const x = e.clientX - rect.left;
    const percentage = Math.max(0, Math.min(1, x / rect.width));
    const seconds = percentage * videoDuration;
    
    setDragEnd(seconds);
  };

  const handleTimelineMouseUp = () => {
    if (isDragging && dragStart !== null && dragEnd !== null) {
      const start = Math.min(dragStart, dragEnd);
      const end = Math.max(dragStart, dragEnd);
      
      if (end - start > 0.5) { // At least 0.5 seconds
        setStartTime(formatTime(start));
        setEndTime(formatTime(end));
      }
    }
    
    setIsDragging(false);
    setDragStart(null);
    setDragEnd(null);
  };

  // Keyboard shortcuts
  useEffect(() => {
    const handleKeyPress = (e: KeyboardEvent) => {
      if (!playerRef.current || !videoDuration) return;
      
      // Spacebar to play/pause
      if (e.code === 'Space' && document.activeElement?.tagName !== 'INPUT') {
        e.preventDefault();
        try {
          const state = playerRef.current.getPlayerState();
          if (state === 1) { // Playing
            playerRef.current.pauseVideo();
          } else {
            playerRef.current.playVideo();
          }
        } catch (e) {
          // Ignore errors
        }
      }
      
      // Arrow keys to seek
      if (e.code === 'ArrowLeft' && document.activeElement?.tagName !== 'INPUT') {
        e.preventDefault();
        seekToTime(Math.max(0, currentTime - 5));
      }
      if (e.code === 'ArrowRight' && document.activeElement?.tagName !== 'INPUT') {
        e.preventDefault();
        seekToTime(Math.min(videoDuration, currentTime + 5));
      }
      
      // '[' to set start, ']' to set end
      if (e.key === '[' && document.activeElement?.tagName !== 'INPUT') {
        e.preventDefault();
        setStartTime(formatTime(currentTime));
      }
      if (e.key === ']' && document.activeElement?.tagName !== 'INPUT') {
        e.preventDefault();
        setEndTime(formatTime(currentTime));
      }
    };

    window.addEventListener('keydown', handleKeyPress);
    return () => window.removeEventListener('keydown', handleKeyPress);
  }, [currentTime, videoDuration]);

  // Handle mouse up globally for drag
  useEffect(() => {
    const handleMouseUp = () => {
      if (isDragging && dragStart !== null && dragEnd !== null) {
        const start = Math.min(dragStart, dragEnd);
        const end = Math.max(dragStart, dragEnd);
        
        if (end - start > 0.5) { // At least 0.5 seconds
          setStartTime(formatTime(start));
          setEndTime(formatTime(end));
        }
        
        setIsDragging(false);
        setDragStart(null);
        setDragEnd(null);
      }
    };

    const handleMouseMove = (e: MouseEvent) => {
      if (isDragging && timelineRef.current && videoDuration && dragStart !== null) {
        const rect = timelineRef.current.getBoundingClientRect();
        const x = e.clientX - rect.left;
        const percentage = Math.max(0, Math.min(1, x / rect.width));
        const seconds = percentage * videoDuration;
        setDragEnd(seconds);
      }
    };

    if (isDragging) {
      window.addEventListener('mouseup', handleMouseUp);
      window.addEventListener('mousemove', handleMouseMove);
    }
    
    return () => {
      window.removeEventListener('mouseup', handleMouseUp);
      window.removeEventListener('mousemove', handleMouseMove);
    };
  }, [isDragging, dragStart, dragEnd, videoDuration]);

  const handleAddClip = () => {
    if (!startTime || !endTime) {
      setError('Please set both start and end times');
      return;
    }

    const startSeconds = parseTime(startTime);
    const endSeconds = parseTime(endTime);

    if (startSeconds >= endSeconds) {
      setError('Start time must be less than end time');
      return;
    }

    if (endSeconds > videoDuration) {
      setError('End time exceeds video duration');
      return;
    }

    const newClip: Clip = {
      id: Date.now().toString(),
      start: startTime,
      end: endTime,
    };

    setClips([...clips, newClip]);
    setStartTime('');
    setEndTime('');
    setError('');
  };

  const handleRemoveClip = (id: string) => {
    setClips(clips.filter(clip => clip.id !== id));
  };

  const handleCreateClips = async () => {
    if (clips.length === 0) {
      setError('Please add at least one clip');
      return;
    }

    setIsCreatingClips(true);
    setError('');

    try {
      const response = await fetch('http://localhost:4999/api/cut_clips', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({
          video_id: videoId,
          clips: clips.map(clip => ({ start: clip.start, end: clip.end })),
        }),
      });

      if (response.ok) {
        // Download the ZIP file
        const blob = await response.blob();
        const url = window.URL.createObjectURL(blob);
        const a = document.createElement('a');
        a.href = url;
        a.download = `${videoId}_clips.zip`;
        document.body.appendChild(a);
        a.click();
        window.URL.revokeObjectURL(url);
        document.body.removeChild(a);
        
        alert('Clips created successfully!');
      } else {
        const data = await response.json();
        setError(data.error || 'Failed to create clips');
      }
    } catch (error) {
      setError('Failed to connect to server');
      console.error('Error:', error);
    } finally {
      setIsCreatingClips(false);
    }
  };

  return (
    <div className="min-h-screen bg-gray-50 py-8">
      <div className="max-w-4xl mx-auto px-4">
        <h1 className="text-3xl font-bold text-center text-gray-900 mb-8">
          YouTube Video Clipper
        </h1>
        
        <form onSubmit={handleSubmit} className="bg-white rounded-lg shadow-md p-6 mb-6">
          <div className="mb-4">
            <label htmlFor="videoUrl" className="block text-sm font-medium text-gray-700 mb-2">
              YouTube Video URL
            </label>
            <input
              type="url"
              id="videoUrl"
              value={videoUrl}
              onChange={(e) => setVideoUrl(e.target.value)}
              placeholder="https://www.youtube.com/watch?v=..."
              className="w-full px-3 py-2 border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-transparent"
              required
            />
          </div>
          
          <button
            type="submit"
            disabled={isLoading}
            className="w-full bg-blue-600 text-white py-2 px-4 rounded-md hover:bg-blue-700 focus:outline-none focus:ring-2 focus:ring-blue-500 focus:ring-offset-2 disabled:opacity-50 disabled:cursor-not-allowed"
          >
            {isLoading ? 'Loading...' : 'Load Video'}
          </button>
          
          {error && (
            <div className="mt-4 p-3 bg-red-100 border border-red-400 text-red-700 rounded-md">
              {error}
            </div>
          )}
        </form>

        {videoId && (
          <div className="space-y-6">
            <div className="bg-white rounded-lg shadow-md p-6">
              <h2 className="text-xl font-semibold text-gray-900 mb-4">Video Player</h2>
              <div className="relative w-full" style={{ paddingBottom: '56.25%' }}>
                <div ref={playerDivRef} className="absolute top-0 left-0 w-full h-full rounded-md" />
              </div>
              <div className="mt-4 flex items-center justify-between">
                <div className="text-sm text-gray-600">
                  Current Time: <span className="font-mono font-semibold">{formatTime(currentTime)}</span>
                  {videoDuration > 0 && (
                    <span className="ml-2">/ {formatTime(videoDuration)}</span>
                  )}
                </div>
                <button
                  onClick={handleDownload}
                  disabled={isDownloading}
                  className="bg-green-600 text-white py-2 px-4 rounded-md hover:bg-green-700 focus:outline-none focus:ring-2 focus:ring-green-500 focus:ring-offset-2 disabled:opacity-50 disabled:cursor-not-allowed"
                >
                  {isDownloading ? 'Downloading...' : 'Download Video'}
                </button>
              </div>
            </div>

            {videoDuration > 0 && (
              <div className="bg-white rounded-lg shadow-md p-6">
                <h2 className="text-xl font-semibold text-gray-900 mb-4">Select Clips</h2>
                
                {/* Visual Timeline Scrubber */}
                <div className="mb-6">
                  <div className="mb-2 flex items-center justify-between text-sm text-gray-600">
                    <span>Timeline (click to seek, drag to select range)</span>
                    <span className="text-xs">Shortcuts: Space=Play/Pause, ←→=Seek ±5s, [=Start, ]=End</span>
                  </div>
                  <div
                    ref={timelineRef}
                    className="relative h-16 bg-gray-200 rounded-lg cursor-pointer overflow-hidden"
                    onClick={handleTimelineClick}
                    onMouseDown={handleTimelineMouseDown}
                    onMouseMove={handleTimelineMouseMove}
                  >
                    {/* Existing clips visualization */}
                    {clips.map((clip) => {
                      const startPercent = (parseTime(clip.start) / videoDuration) * 100;
                      const endPercent = (parseTime(clip.end) / videoDuration) * 100;
                      const width = endPercent - startPercent;
                      return (
                        <div
                          key={clip.id}
                          className="absolute h-full bg-blue-400 opacity-60 border-l-2 border-r-2 border-blue-600"
                          style={{
                            left: `${startPercent}%`,
                            width: `${width}%`,
                          }}
                          title={`${clip.start} - ${clip.end}`}
                        />
                      );
                    })}
                    
                    {/* Current drag selection */}
                    {isDragging && dragStart !== null && dragEnd !== null && (
                      <div
                        className="absolute h-full bg-purple-400 opacity-70 border-l-2 border-r-2 border-purple-600"
                        style={{
                          left: `${(Math.min(dragStart, dragEnd) / videoDuration) * 100}%`,
                          width: `${(Math.abs(dragEnd - dragStart) / videoDuration) * 100}%`,
                        }}
                      />
                    )}
                    
                    {/* Current playback position */}
                    <div
                      className="absolute top-0 bottom-0 w-0.5 bg-red-600 z-10"
                      style={{
                        left: `${(currentTime / videoDuration) * 100}%`,
                      }}
                    >
                      <div className="absolute -top-1 left-1/2 transform -translate-x-1/2 w-3 h-3 bg-red-600 rounded-full border-2 border-white" />
                    </div>
                    
                    {/* Time markers */}
                    <div className="absolute bottom-0 left-0 right-0 h-4 flex items-end justify-between px-2 text-xs text-gray-500">
                      <span>0:00</span>
                      <span>{formatTime(videoDuration)}</span>
                    </div>
                  </div>
                  
                  {/* Drag selection preview */}
                  {isDragging && dragStart !== null && dragEnd !== null && (
                    <div className="mt-2 text-sm text-purple-600 font-mono">
                      Selecting: {formatTime(Math.min(dragStart, dragEnd))} → {formatTime(Math.max(dragStart, dragEnd))}
                    </div>
                  )}
                </div>
                
                <div className="grid grid-cols-1 md:grid-cols-2 gap-4 mb-4">
                  <div>
                    <label className="block text-sm font-medium text-gray-700 mb-2">
                      Start Time
                    </label>
                    <div className="flex gap-2">
                      <input
                        type="text"
                        value={startTime}
                        onChange={(e) => setStartTime(e.target.value)}
                        placeholder="00:00:00 or 00:00"
                        className="flex-1 px-3 py-2 border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500"
                      />
                      <button
                        type="button"
                        onClick={handleSetStartTime}
                        className="bg-blue-600 text-white px-4 py-2 rounded-md hover:bg-blue-700"
                      >
                        Set
                      </button>
                    </div>
                  </div>
                  
                  <div>
                    <label className="block text-sm font-medium text-gray-700 mb-2">
                      End Time
                    </label>
                    <div className="flex gap-2">
                      <input
                        type="text"
                        value={endTime}
                        onChange={(e) => setEndTime(e.target.value)}
                        placeholder="00:00:00 or 00:00"
                        className="flex-1 px-3 py-2 border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500"
                      />
                      <button
                        type="button"
                        onClick={handleSetEndTime}
                        className="bg-blue-600 text-white px-4 py-2 rounded-md hover:bg-blue-700"
                      >
                        Set
                      </button>
                    </div>
                  </div>
                </div>

                <button
                  onClick={handleAddClip}
                  className="w-full bg-purple-600 text-white py-2 px-4 rounded-md hover:bg-purple-700 focus:outline-none focus:ring-2 focus:ring-purple-500 focus:ring-offset-2 mb-4"
                >
                  Add Clip
                </button>

                {clips.length > 0 && (
                  <div className="mb-4">
                    <h3 className="text-lg font-medium text-gray-900 mb-2">Selected Clips ({clips.length})</h3>
                    <div className="space-y-2">
                      {clips.map((clip) => (
                        <div
                          key={clip.id}
                          className="flex items-center justify-between p-3 bg-gray-50 rounded-md"
                        >
                          <span className="font-mono text-sm">
                            {clip.start} → {clip.end}
                          </span>
                          <button
                            onClick={() => handleRemoveClip(clip.id)}
                            className="text-red-600 hover:text-red-800 text-sm font-medium"
                          >
                            Remove
                          </button>
                        </div>
                      ))}
                    </div>
                  </div>
                )}

                <button
                  onClick={handleCreateClips}
                  disabled={isCreatingClips || clips.length === 0}
                  className="w-full bg-green-600 text-white py-3 px-4 rounded-md hover:bg-green-700 focus:outline-none focus:ring-2 focus:ring-green-500 focus:ring-offset-2 disabled:opacity-50 disabled:cursor-not-allowed font-semibold"
                >
                  {isCreatingClips ? 'Creating Clips...' : `Create ${clips.length} Clip${clips.length !== 1 ? 's' : ''}`}
                </button>
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
}