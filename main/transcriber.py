import subprocess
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
        logger.info(f"Transcription completed for {file_path.name}")

        txt_file = output_dir / f"{file_path.stem}.txt"
        return txt_file
    except subprocess.CalledProcessError as e:
        logger.error(f"Transcription failed for {file_path.name}: {e.stderr}")
        raise
