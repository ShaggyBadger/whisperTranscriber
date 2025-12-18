from main import logger_setup
from main import config
from main import db
import logging
logger = logging.getLogger(__name__)
import requests
from filelock import FileLock, Timeout
from pathlib import Path
import sys
import json
from requests_toolbelt.multipart.decoder import MultipartDecoder
from main.models import Jobs
from main.transcriber import transcribe_audio

lock = FileLock(config.LOCK_PATH) # Lock file to prevent multiple instances

def check_server_status():
    '''Check if the server is reachable. Returns True if reachable, False otherwise.'''
    try:
        logger.info("Checking server status...")
        response = requests.get(config.SERVER_URL + "/status")
        logger.debug(f'API endpoint: {config.SERVER_URL + "/status"}')

        if response.status_code != 200:
            logger.error(f"Server returned status code {response.status_code}")
            return False
        
        data = response.json()
        logger.debug(f'response data packet: \n{data}')
        if data.get("status") != 'running':
            logger.error(f"Unexpected server status: {data.get('status')}")
            return False
        
        logger.info("Server status is running.")
        return True

    except requests.RequestException as e:
        logger.error(f"Failed to reach server: {e}")
        return False

def request_new_job():
    '''Request a new task from the server. Returns task data if available, None otherwise.'''
    try:
        response = requests.get(config.SERVER_URL + "/request-new-job")
        logger.debug(f'new_job api endpoint response: {response}')
        if response.status_code != 200:
            logger.error(f"Server returned status code {response.status_code}")
            raise RuntimeError(f"Server error: {response.status_code}")

        data = response.json()  # parse the JSON response
        if data.get("job_available"):
            logger.info(f"Received job: {data.get('ulid')}")
            logger.debug(f'job data in json i guess:\n{data}')
            logger.debug(f'job data type: {type(data)}')
            return data
        else:
            logger.info("No new jobs available")
            return None
    except requests.RequestException as e:
        logger.error(f"Failed to reach server: {e}")
        return False

def save_job_to_db(task_data):
    '''Save the job info to the database.'''
    logging.info(f"Saving job {task_data.get('ulid')} to database.")
    db_session = db.SessionLocal()
    try:
        job = Jobs(
            ulid=task_data.get('ulid'),
            status='pending',
            file_name=task_data.get('file_name'),
            file_path=str(config.TEMP_MP3_PATH)
        )
        db_session.add(job)
        #db_session.commit()
        logger.info(f"Job {job.ulid} saved to database.")

        return True
    except Exception as e:
        logger.error(f"Failed to save job to database: {e}")
        db_session.rollback()
        raise
    
    finally:
        db_session.close()

def request_mp3(ulid):
    logger.info(f'Starting request_mp3 function. ULID input: {ulid}')
    url = f"{config.SERVER_URL}/request-mp3/{ulid}"
    logger.debug(f'Request MP3 URL: {url}')
    try:
        response = requests.get(url, stream=True)
        if response.status_code != 200:
            logger.error(f"Failed to download MP3: {response.status_code} {response.text}")
            return None

        # Stream the content to the file
        with open(config.TEMP_MP3_PATH, "wb") as f:
            for chunk in response.iter_content(chunk_size=8192):
                if chunk:
                    f.write(chunk)

        logger.info(f"Downloaded MP3 to {config.TEMP_MP3_PATH}")
        return True

    except requests.RequestException as e:
        logger.error(f"Error requesting MP3: {e}")
        return None

def main_loop():
    logger.info("Program started successfully.")
    
    while True:
        if not check_server_status():
            # stop the program if server is unreachable
            logger.error("Server is unreachable. Shutting down.")
            sys.exit(1)
        
        logger.info("Checking for new jobs...")
        job = request_new_job() # general info on the job --> dictionary
        logger.debug(f'job input - variable type: {type(job)}\n{job}')
        job_ulid = job.get('ulid')

        if job:
            logger.info(f"Processing a new job: {job.get('ulid')}")

            request_mp3(job_ulid) # download the mp3 file

            # save job to database
            if save_job_to_db(job):
                logger.info(f"Job {job.get('ulid')} saved successfully.")
            else:
                logger.error(f"Failed to save job {job.get('ulid')}. Skipping.")
                continue
            break
            # send job to be transcribed
            transcribe_audio(
                config.TEMP_MP3_PATH,
                config.TEMP_DIR
            )
            

        
        else:
            logger.info("No new tasks available. Shutting down.")
            break    

if __name__ == "__main__":
    logger_setup.setup_logging(log_file="app.log", level=logging.DEBUG)
    try:
        # Will wait up to 5 seconds to acquire the lock
        with lock.acquire(timeout=5):
            main_loop() # run the program
    except Timeout:
        logger.error("Attempted to open more than one instance of the program. Another instance is already running. Exiting this instance.")
        sys.exit(1)