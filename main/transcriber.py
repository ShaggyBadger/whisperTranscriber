import subprocess
import time
import logging
import requests
from main import config
from main.db import update_database # Import the centralized update_database function
from main.models import Jobs

logger = logging.getLogger(__name__)

def transcribe_audio(ulid, file_path, model="medium"):
    logger.info(f"Starting transcription for {file_path.name}")
    start_time = time.time()
    update_database(ulid, status='transcribing')

    p = subprocess.Popen(
        [
            "whisper",
            str(file_path),
            "--model", model,
            "--language", "English",
            "--output_format", "txt",
            "--output_dir", str(config.TEMP_DIR)
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True
    )

    HEARTBEAT_INTERVAL = 15

    while p.poll() is None:
        send_heartbeat(ulid)
        time.sleep(HEARTBEAT_INTERVAL)

    stdout, stderr = p.communicate()

    if p.returncode != 0:
        logger.error(f"Whisper failed: {stderr}")
        let_server_know_of_error(ulid, stderr)
        raise RuntimeError("Transcription failed")

    # After process completes
    
    # Dynamically construct the expected transcription output file path
    # Whisper names the output file based on the input audio file's stem
    # and places it in the specified output directory.
    expected_transcript_path = config.TEMP_DIR / f"{file_path.stem}.txt"

    if not expected_transcript_path.exists():
        raise FileNotFoundError(
            f"Expected transcript not found: {expected_transcript_path}"
        )

    logger.info("Whisper transcription completed successfully")

    update_database(ulid, status='complete - sending to server')
    end_time = time.time()
    logger.info(f'total seconds spent transcribing: {end_time - start_time}')
    return expected_transcript_path

