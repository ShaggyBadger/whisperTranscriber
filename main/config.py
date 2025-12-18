from pathlib import Path

SERVER_URL = "http://192.168.68.66:5000"

BASE_DIR = Path(__file__).resolve().parent

LOCK_PATH = BASE_DIR / "whisperTranscriber.lock"

TEMP_DIR = BASE_DIR / "whisperFiles"
TEMP_DIR.mkdir(parents=True, exist_ok=True)

TEMP_MP3_PATH = TEMP_DIR / "task_audio.mp3"
TEMP_MP3_PATH.parent.mkdir(parents=True, exist_ok=True)

TEMP_TRANSCRIPT_PATH = TEMP_DIR / "task_transcript.txt"
TEMP_TRANSCRIPT_PATH.parent.mkdir(parents=True, exist_ok=True)