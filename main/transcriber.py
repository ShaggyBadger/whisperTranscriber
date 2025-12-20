import subprocess
import time
import logging
import requests, json
from main import config
from main.db import update_database # Import the centralized update_database function
from main.models import Jobs
import os

logger = logging.getLogger(__name__)

def send_heartbeat(ulid):
    url = f'{config.SERVER_URL}/heartbeat/{ulid}'
    try:
        response = requests.get(url)
        data = response.json()
    except Exception as e:
        logging.debug(f'Failure to communicate with server: {e}')
        pass

def transcribe_audio(ulid, file_path, model="medium", num_threads=3):
    logger.info(f"Starting transcription for {file_path.name}")
    start_time = time.time()
    update_database(ulid, new_status='transcribing')

    # Limit number of CPU threads
    env = os.environ.copy()
    env["OMP_NUM_THREADS"] = str(num_threads)
    env["MKL_NUM_THREADS"] = str(num_threads)

    p = subprocess.Popen(
        [
            "whisper",
            str(file_path),
            "--model", model,
            "--language", "English",
            "--output_format", "txt",
            "--output_dir", str(config.TEMP_DIR),
            "--device", "cpu"  # force CPU
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        env=env
    )

    HEARTBEAT_INTERVAL = 15
    
    while p.poll() is None:
        send_heartbeat(ulid)
        time.sleep(HEARTBEAT_INTERVAL)

    stdout, stderr = p.communicate()

    if p.returncode != 0:
        logger.error(f"Whisper failed: {stderr}")
        raise RuntimeError("Transcription failed")

    expected_transcript_path = config.TEMP_DIR / f"{file_path.stem}.txt"

    if not expected_transcript_path.exists():
        raise FileNotFoundError(
            f"Expected transcript not found: {expected_transcript_path}"
        )

    logger.info("Whisper transcription completed successfully")

    update_database(ulid, new_status='complete - sending to server')
    end_time = time.time()
    logger.info(f'Total seconds spent transcribing: {end_time - start_time}')

    return expected_transcript_path
