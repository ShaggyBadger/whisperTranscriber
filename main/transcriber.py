import subprocess
from tqdm import tqdm
import logging
logger = logging.getLogger(__name__)

def transcribe_audio(file_path, output_dir, model='medium'):
    logger.info(f"Starting transcription for {file_path.name} using model {model}")
    try:
        result = subprocess.run([
            "whisper",
            str(file_path),
            "--model", model,
            "--language", "English",
            "--output_format", "txt",
            "--output_dir", str(output_dir)
        ], capture_output=True, text=True, check=True)
        tqdm.write(f"✅ Finished: {file_path.name}")
        logger.info(f"Transcription completed for {file_path.name}")
    except subprocess.CalledProcessError as e:
        tqdm.write(f"❌ Error: {file_path.name}\n{e.stderr}")
        logger.error(f"Transcription failed for {file_path.name}: {e.stderr}")
        raise
