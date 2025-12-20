from main import logger_setup
from main import config
from main import db
from time import time
import logging
logger = logging.getLogger(__name__)
import requests
from filelock import FileLock, Timeout
from pathlib import Path
import sys
import json
from requests_toolbelt.multipart.encoder import MultipartEncoder # Import for sending multipart data
from requests_toolbelt.multipart.decoder import MultipartDecoder
from main.models import Jobs
from main.transcriber import transcribe_audio
from main.db import update_database # Import the centralized update_database function

def check_server_status():
    logger.info('Checking if server is available...')
    url = f"{config.SERVER_URL}/status"
    try:
        response = requests.get(url)
        data = response.json()
        logger.debug(f'server check status info: {data}')

        if data.get('status') != 'running':
            return False
        
        return True
    except Exception as e:
        logging.error(f'Error checking server: {e}. Probably that means the server is not running')
        return False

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

def return_job(ulid, transcript_filepath):
    logger.info(f"Returning job {ulid} to server with transcript.")
    url = f"{config.SERVER_URL}/return-job"

    # Read the transcript file content
    try:
        with open(transcript_filepath, "r", encoding="utf-8") as f:
            transcript_content = f.read()
    except Exception as e:
        logger.error(f"Failed to read transcript file {transcript_filepath}: {e}")
        return False

    # Prepare data for multipart request
    fields = {
        "ulid": str(ulid),
        "transcript": transcript_content,
    }

    m = MultipartEncoder(fields=fields)

    try:
        response = requests.post(
            url,
            data=m,
            headers={"Content-Type": m.content_type},
            timeout=config.SERVER_TIMEOUT
        )
        response.raise_for_status()  # Raise an exception for HTTP errors (4xx or 5xx)
        logger.info(f"Job {ulid} returned successfully. Server response: {response.status_code}")
        return True
    except requests.exceptions.RequestException as e:
        logger.error(f"Failed to return job {ulid}: {e}")
        return False
    except Exception as e:
        logger.error(f"An unexpected error occurred while returning job {ulid}: {e}")
        return False

def check_server_has_transcript(ulid):
    """
    Queries the server to see if it already has the transcript for a given ULID.
    Returns True if server has it, False otherwise (including network errors).
    """
    url = f"{config.SERVER_URL}/check-transcript-status/{ulid}"
    try:
        response = requests.get(url, timeout=config.SERVER_TIMEOUT)
        response.raise_for_status() # Raise an exception for HTTP errors (4xx or 5xx)
        data = response.json()
        return data.get("has_transcript", False)
    except requests.exceptions.RequestException as e:
        logger.error(f"Failed to query server for transcript status of job {ulid}: {e}")
        return False
    except Exception as e:
        logger.error(f"An unexpected error occurred while checking server transcript status for job {ulid}: {e}")
        return False

def resubmit_unsent_jobs():
    """
    Identifies jobs that were transcribed but not sent to the server (status='transcribed_awaiting_submission')
    and attempts to resubmit them.
    """
    logger.info("Checking for unsent jobs to resubmit...")
    db_session = db.SessionLocal()
    try:
        unsent_jobs = db_session.query(Jobs).filter(Jobs.status == 'transcribed_awaiting_submission').all()
        if not unsent_jobs:
            logger.info("No unsent jobs found.")
            return

        for job_entry in unsent_jobs:
            ulid = job_entry.ulid
            logger.info(f"Attempting to resubmit job {ulid} (status: awaiting_submission).")
            
            # Reconstruct path based on original file_name (assuming file_name stored correctly)
            # This needs to match how the original transcript file was named and stored.
            # Currently in transcriber.py, it uses file_path.stem which refers to TEMP_MP3_PATH
            # So, the actual transcript name will be like "task_audio.txt"
            expected_transcript_path = config.TEMP_TRANSCRIPT_PATH

            if not expected_transcript_path.exists():
                logger.error(f"Transcript file for job {ulid} not found at {expected_transcript_path}. Marking as failed.")
                job_entry.status = 'failed_local_file_missing'
                db_session.commit()
                continue
            
            # Check server for transcript status
            if check_server_has_transcript(ulid):
                logger.info(f"Server already has transcript for job {ulid}. Marking as completed.")
                job_entry.status = 'completed'
                db_session.commit()
                # Clean up local file since server has it
                try:
                    expected_transcript_path.unlink(missing_ok=True)
                    logger.info(f"Cleaned up {expected_transcript_path} for job {ulid}.")
                except Exception as e:
                    logger.error(f"Failed to clean up {expected_transcript_path} for job {ulid}: {e}")
                continue # Move to next job

            # Server doesn't have it, attempt to resubmit
            if return_job(ulid, expected_transcript_path):
                logger.info(f"Successfully resubmitted job {ulid}.")
                job_entry.status = 'completed'
                db_session.commit()
                # Clean up local file after successful resubmission
                try:
                    expected_transcript_path.unlink(missing_ok=True)
                    logger.info(f"Cleaned up {expected_transcript_path} for job {ulid}.")
                except Exception as e:
                    logger.error(f"Failed to clean up {expected_transcript_path} for job {ulid}: {e}")
            else:
                logger.warning(f"Failed to resubmit job {ulid}. Will retry on next startup.")
                # Keep status as 'transcribed_awaiting_submission' for retry
                db_session.rollback() # Rollback any potential partial changes

    except Exception as e:
        logger.error(f"An error occurred during unsent job resubmission: {e}")
        db_session.rollback()
    finally:
        db_session.close()

def request_new_job():
    logger.info(f'requesting new job from the server')
    url = f'{config.SERVER_URL}/request-new-job'
    
    response = requests.get(url)
    data = response.json()

    if data.get('job_available'):
        return data
    
    return None

def main_loop(retry=True, interval=60):
    logger.info("\n*******\n\n*****Program started successfully.*****")
    
    while True:
        if not check_server_status():
            # stop the program if server is unreachable
            logger.error("Server is unreachable. Shutting down.")
            sys.exit(1)
        
        logger.info("Checking for new jobs...")
        job = request_new_job() # general info on the job --> dictionary

        if job:
            job_ulid = job.get('ulid')
            whisper_model = job.get('whisper_model', 'medium') # default to medium just in case
            logger.info(f"Processing a new job: {job.get('ulid')}")
            
            transcript_filepath = None # Initialize to None

            try:
                request_mp3(job_ulid) # download the mp3 file

                # save job to database
                db_session = db.SessionLocal()
                try:
                    job_entry = Jobs(
                        ulid=job_ulid,
                        status='pending',
                        file_name=job.get('file_name'),
                        file_path=str(config.TEMP_MP3_PATH)
                    )
                    db_session.add(job_entry)
                    db_session.commit()
                    logger.info(f"Job {job_ulid} saved to database with status 'pending'.")
                except Exception as e:
                    logger.error(f"Failed to save job {job_ulid} to database: {e}")
                    db_session.rollback()
                    continue # Skip to next loop iteration
                finally:
                    db_session.close()

                # send job to be transcribed
                transcript_filepath = transcribe_audio(
                    job_ulid,
                    config.TEMP_MP3_PATH,
                    model=whisper_model
                )

                # Return transcript to server
                return_status = return_job(job_ulid, transcript_filepath)

                if transcript_filepath and return_status:
                    logger.info(f"Successfully returned job {job_ulid}.")

                    # Update job status in DB as completed
                    db_session = db.SessionLocal()
                    try:
                        job_entry = db_session.query(Jobs).filter_by(ulid=job_ulid).first()
                        if job_entry:
                            job_entry.status = 'completed'
                            db_session.commit()
                            logger.info(f"Job {job_ulid} status updated to 'completed' in DB.")
                            # Mark for deletion as it's been successfully submitted
                            cleanup_transcript_file = True
                    except Exception as e:
                        logger.error(f"Failed to update job {job_ulid} status to 'completed' in DB: {e}")
                        db_session.rollback()
                    finally:
                        db_session.close()

                else: # it didn't get to the server!!!!
                    logger.error(f"Failed to return job {job_ulid} or transcription failed. Marking as awaiting resubmission.")

                    # Update job status in DB as 'transcribed_awaiting_submission'
                    db_session = db.SessionLocal()

                    try:
                        job_entry = db_session.query(Jobs).filter_by(ulid=job_ulid).first()
                        if job_entry:
                            job_entry.status = 'transcribed_awaiting_submission'
                            db_session.commit()
                            logger.info(f"Job {job_ulid} status updated to 'transcribed_awaiting_submission' in DB.")
                    except Exception as e:
                        logger.error(f"Failed to update job {job_ulid} status to 'transcribed_awaiting_submission' in DB: {e}")
                        db_session.rollback()
                   
                    finally:
                        db_session.close()

            except RuntimeError as e: # Catch transcription specific errors
                logger.error(f"Transcription or related process failed for job {job_ulid}: {e}")
                # Update job status in DB as failed
                db_session = db.SessionLocal()

                try:
                    job_entry = db_session.query(Jobs).filter_by(ulid=job_ulid).first()
                    if job_entry:
                        job_entry.status = 'failed'
                        db_session.commit()
                        logger.info(f"Job {job_ulid} status updated to 'failed' in DB due to RuntimeError.")
                except Exception as e:
                    logger.error(f"Failed to update job {job_ulid} status to 'failed' in DB: {e}")
                    db_session.rollback()
                finally:
                    db_session.close()

            except Exception as e: # Catch any other unexpected errors
                logger.error(f"An unexpected error occurred during job {job_ulid} processing: {e}")
                # Update job status in DB as failed
                db_session = db.SessionLocal()
                try:
                    job_entry = db_session.query(Jobs).filter_by(ulid=job_ulid).first()
                    if job_entry:
                        job_entry.status = 'failed'
                        db_session.commit()
                        logger.info(f"Job {job_ulid} status updated to 'failed' in DB due to unexpected error.")
                except Exception as e:
                    logger.error(f"Failed to update job {job_ulid} status to 'failed' in DB: {e}")
                    db_session.rollback()
                finally:
                    db_session.close()
            
            # finally:
            #     # Clean up temporary files
            #     if config.TEMP_MP3_PATH.exists():
            #         try:
            #             config.TEMP_MP3_PATH.unlink(missing_ok=True)
            #             logger.info(f"Cleaned up {config.TEMP_MP3_PATH}")
            #         except Exception as e:
            #             logger.error(f"Failed to clean up {config.TEMP_MP3_PATH}: {e}")
            #     # Only clean up transcript if it was successfully submitted
            #     if cleanup_transcript_file and transcript_filepath and transcript_filepath.exists():
            #         try:
            #             transcript_filepath.unlink(missing_ok=True)
            #             logger.info(f"Cleaned up {transcript_filepath}")
            #         except Exception as e:
            #             logger.error(f"Failed to clean up {transcript_filepath}: {e}")
        
        else:
            if retry:
                logger.info(f"No new tasks. Retrying in {interval} seconds")
                time.sleep(interval)
            else:
                logger.info("No new tasks available. Shutting down.")

lock = FileLock(config.LOCK_PATH)

if __name__ == "__main__":
    logger_setup.setup_logging(log_file="app.log", level=logging.INFO)
    try:
        # Will wait up to 5 seconds to acquire the lock
        with lock.acquire(timeout=5):
            resubmit_unsent_jobs() # Attempt to resubmit any jobs from previous runs
            main_loop() # run the program
    except Timeout:
        logger.error("Attempted to open more than one instance of the program. Another instance is already running. Exiting this instance.")
        sys.exit(1)