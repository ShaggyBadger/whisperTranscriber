from main import logger_setup
import logging
logger = logging.getLogger(__name__)
import requests
from . import config
from filelock import FileLock, Timeout
from pathlib import Path
import sys
import json
from requests_toolbelt.multipart.decoder import MultipartDecoder
from main.models import Jobs

lock = FileLock(config.LOCK_PATH) # Lock file to prevent multiple instances

def check_server_status():
    '''Check if the server is reachable. Returns True if reachable, False otherwise.'''
    try:
        logging.info("Checking server status...")
        response = requests.get(config.SERVER_URL + "/status")

        if response.status_code == 200:
            logger.info("Server is reachable.")
            return True
        else:
            logger.error(f"Server returned status code {response.status_code}")
            return False
    except requests.RequestException as e:
        logger.error(f"Failed to reach server: {e}")
        return False

def request_new_task():
    '''Request a new task from the server. Returns task data if available, None otherwise.'''
    try:
        response = requests.get(config.SERVER_URL + "/new_task")
        if response.status_code != 200:
            logger.error(f"Server returned status code {response.status_code}")
            raise RuntimeError(f"Server error: {response.status_code}")

        content_type = response.headers.get("Content-Type")
        decoder = MultipartDecoder.from_response(response)

        task_data = None # should be json with the job info in it
        audio_bytes = None

        for part in decoder.parts:
            logger.info(f"Processing part with headers: {part.headers}")
            
            disposition = part.headers.get(b'Content-Disposition', b'').decode()
            if 'name="task_data"' in disposition:
                task_data = json.loads(part.text)
            elif 'name="audio_file"' in disposition:
                audio_bytes = part.content  # raw mp3 bytes

        # Save audio 
        if audio_bytes:
            # Save the audio file to a temporary location
            with open(config.TEMP_MP3_PATH, "wb") as f:
                f.write(audio_bytes)
                logger.info(f"Saved audio file to {config.TEMP_MP3_PATH}")
        
        logger.info(f"Received task data: {task_data}. Conntinuing processing....")
        return task_data

    except requests.RequestException as e:
        logger.error(f"Failed to reach server: {e}")
        return False

def save_job_to_db(task_data):
    '''Save the job info to the database.'''
    try:
        logging.info(f"Saving job {task_data['ulid']} to database.")
        job = Jobs(
            ulid=task_data.get('ulid'),
            status='pending',
            file_name=task_datal.get('file_name'),
            file_path=str(config.TEMP_MP3_PATH)
        )
        db.session.add(job)
        db.session.commit()
        logger.info(f"Job {job.ulid} saved to database.")

        return True
    except Exception as e:
        logger.error(f"Failed to save job to database: {e}")
        db.session.rollback()
        raise

def main_loop():
    logger.info("Program started successfully.")
    
    while True:
        if not check_server_status():
            # stop the program if server is unreachable
            logger.error("Server is unreachable. Shutting down.")
            sys.exit(1)
        
        logger.info("Checking for new tasks...")
        task = request_new_task()
        if task:
            logger.info(f"Processing task: {task}")
            # save job to database
            if save_job_to_db(task):
                logger.info(f"Job {task['ulid']} saved successfully.")
            else:
                logger.error(f"Failed to save job {task['ulid']}. Skipping.")
                continue
            
            # send job to be transcribed
            
            

            # Placeholder for task processing logic
            # process_task(task)
        else:
            logger.info("No new tasks available. Shutting down.")
            break    

if __name__ == "__main__":
    logger_setup.setup_logging(log_file="app.log", level=logging.INFO)
    try:
        # Will wait up to 5 seconds to acquire the lock
        with lock.acquire(timeout=5):
            main_loop() # run the program
    except Timeout:
        logger.error("Attempted to open more than one instance of the program. Another instance is already running. Exiting this instance.")
        sys.exit(1)