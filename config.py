# config.py
import os
from typing import Dict

def get_db_config() -> Dict[str, str]:
    """
    Get database configuration from environment variables or config file.
    Falls back to config_local.py if environment variables are not set.
    """
    # Try to get from environment variables first
    host = os.getenv('DB_HOST')
    user = os.getenv('DB_USER')
    password = os.getenv('DB_PASSWORD')
    database = os.getenv('DB_DATABASE')
    
    # If environment variables are not set, try to import from config_local.py
    if not all([host, user, password, database]):
        try:
            from config_local import db_config
            return db_config
        except ImportError:
            raise ImportError(
                "Database configuration not found. Please either:\n"
                "1. Set environment variables: DB_HOST, DB_USER, DB_PASSWORD, DB_DATABASE\n"
                "2. Create a config_local.py file with your database credentials\n"
                "3. Copy config_template.py to config_local.py and update the values"
            )
    
    return {
        "host": host,
        "user": user,
        "password": password,
        "database": database,
    } 