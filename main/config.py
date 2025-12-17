from pathlib import Path

SERVER_URL = "http://192.168.68.66:5000"
LOCK_PATH = Path("/tmp/whisperTranscriber.lock")
TEMP_MP3_PATH = Path("/tmp/task_audio.mp3")
TEMP_TRANSCRIPT_PATH = Path("/tmp/task_transcript.txt")
TEMP_MP3_PATH.parent.mkdir(parents=True, exist_ok=True)
TEMP_TRANSCRIPT_PATH.parent.mkdir(parents=True, exist_ok=True)