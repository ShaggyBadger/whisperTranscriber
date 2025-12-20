# -- Fix for running as a script
from pathlib import Path
import sys
path_root = Path(__file__).parents[1]
sys.path.append(str(path_root))
# -- End fix

import sqlalchemy as sa
from sqlalchemy.orm import declarative_base, sessionmaker
from alembic import command
from alembic.config import Config
from datetime import datetime, timezone
from main import logger_setup
import logging
logger = logging.getLogger(__name__)

# Build the path to the database file within the 'main' directory
db_path = Path(__file__).parent / "database.db"

Base = declarative_base()
from main import models

engine = sa.create_engine(f"sqlite:///{db_path}")
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

def update_database(job_ulid: str, new_status: str):
    """
    Updates the status of a job in the database.
    """
    db_session = SessionLocal()
    try:
        job = db_session.query(models.Jobs).filter(models.Jobs.ulid == job_ulid).first()
        if job:
            job.status = new_status
            job.updated_at = datetime.now(timezone.utc)
            db_session.commit()
            logger.info(f"Job {job_ulid} status updated to {new_status}")
        else:
            logger.warning(f"Job {job_ulid} not found for status update.")
    except Exception as e:
        db_session.rollback()
        logger.error(f"Error updating job {job_ulid} status to {new_status}: {e}")
        raise
    finally:
        db_session.close()

class DbManagement:
    """
    A class for managing the database. Provides a simple
    command-line interface to apply migrations, generate new
    migration scripts, and other DB tasks.
    """
    def __init__(self):
        logger.info("Starting DB Management Interface")
        self.options = {
            "1": self.initialize_database,
            "2": self.make_migrations,
            "3": self.run_migrations,
            "q": self.quit_program
        }
        self.menu()

    def menu(self):
        while True:
            print("\n***\nDatabase Management Menu:")
            for key, func in self.options.items():
                print(f"{key}: {func.__name__}")
            choice = input("Choose an option: ").strip()
            action = self.options.get(choice)
            if action:
                action()
            else:
                print("Invalid choice. Please try again.\n***\n")

    def get_alembic_config(self):
        """Load the Alembic config."""
        from pathlib import Path
        config_path = Path(__file__).parent / "alembic.ini"
        return Config(str(config_path))

    def initialize_database(self):
        logger.info("Initializing or updating database schema")
        try:
            """Apply all existing migrations (safe to run multiple times)."""
            print("Applying existing migrations...")
            alembic_cfg = self.get_alembic_config()
            command.upgrade(alembic_cfg, "head")
            print("Database initialized or updated to latest schema!")
            logger.info("Database schema is up to date")
        except Exception as e:
            logger.error(f"Error during database initialization: {e}")
            print(f"Error during database initialization: {e}")

    def make_migrations(self):
        logger.info("Generating new migration script")
        try:
            """Generate a new migration script from model changes."""
            alembic_cfg = self.get_alembic_config()
            msg = input("Enter a message for this migration: ").strip()
            if msg:
                command.revision(alembic_cfg, message=msg, autogenerate=True)
                print(f"Migration '{msg}' created!")
                logger.info(f"Migration '{msg}' created successfully")
            else:
                print("No message provided. Migration cancelled.")
        except Exception as e:
            logger.error(f"Error during migration generation: {e}")
            print(f"Error during migration generation: {e}")

    def run_migrations(self):
        logger.info("Applying pending migrations")
        try:
            """Apply pending migrations."""
            print("Applying migrations...")
            alembic_cfg = self.get_alembic_config()
            command.upgrade(alembic_cfg, "head")
            logger.info("Migrations applied successfully")
            print("Migrations applied successfully!")
            logger.info("Migrations applied successfully")
        except Exception as e:
            logger.error(f"Error during migration application: {e}")
            print(f"Error during migration application: {e}")

    def quit_program(self):
        print("Exiting database management.")
        logger.info("Exiting DB Management Interface")
        sys.exit()

if __name__ == "__main__":
    logger_setup.setup_logging(log_file="db.log", level=logging.DEBUG)
    DbManagement()
