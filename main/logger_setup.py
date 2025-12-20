# main/logger_setup.py
import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path
import sys
import coloredlogs

# Create logs directory
LOG_DIR = Path(__file__).parent / "logs"
LOG_DIR.mkdir(exist_ok=True)

# main/logger_setup.py
import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path
import sys
import coloredlogs

# Create logs directory
LOG_DIR = Path(__file__).parent / "logs"
LOG_DIR.mkdir(exist_ok=True)

def setup_logging(
    log_file: str = "app.log",
    level: int = logging.DEBUG, # level of logging. debug is cool but it puts a lot of stuff into the logs
    max_bytes: int = 5_000_000,
    backup_count: int = 20
):
    """
    Configures the root logger for the entire application.
    This should be called only ONCE.
    - Rotating file logging
    - Colored console output
    """
    root_logger = logging.getLogger()
    
    # Don't add handlers if they already exist
    if root_logger.hasHandlers():
        return

    root_logger.setLevel(level)

    # Rotating file handler (plain text)
    fh = RotatingFileHandler(
        filename=LOG_DIR / log_file,
        maxBytes=max_bytes,
        backupCount=backup_count,
        encoding="utf-8"
    )
    fh.setLevel(level)
    fh_formatter = logging.Formatter(
        "%(asctime)s [%(levelname)s] %(name)s: %(message)s"
    )
    fh.setFormatter(fh_formatter)
    root_logger.addHandler(fh)

    # Colored console
    coloredlogs.install(
        level=level,
        logger=root_logger,
        fmt="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%H:%M:%S",
        level_styles={
            'debug': {'color': 'blue'},
            'info': {'color': 'green'},
            'warning': {'color': 'yellow'},
            'error': {'color': 'red', 'bold': True},
            'critical': {'color': 'red', 'bold': True, 'background': 'white'},
        },
        field_styles={
            'name': {'color': 'cyan'},
            'asctime': {'color': 'magenta'}
        }
    )
