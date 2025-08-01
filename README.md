# Questions Dashboard

A Streamlit application for managing and analyzing questions in the Alpha Coach Bot database.

## Setup

### Database Configuration

This application requires database credentials to connect to the MySQL database. You have three options to configure the database connection:

#### Option 1: Environment Variables (Recommended for Production)
Set the following environment variables:
```bash
export DB_HOST="your-database-host.com"
export DB_USER="your-username"
export DB_PASSWORD="your-password"
export DB_DATABASE="your-database-name"
```

#### Option 2: Local Configuration File (Recommended for Development)
1. Copy the template file:
   ```bash
   cp config_template.py config_local.py
   ```
2. Edit `config_local.py` with your actual database credentials:
   ```python
   db_config = {
       "host": "your-database-host.com",
       "user": "your-username",
       "password": "your-password",
       "database": "your-database-name",
   }
   ```

#### Option 3: Direct Configuration
If neither environment variables nor `config_local.py` are available, the application will show an error message with setup instructions.

### Installation

1. Install the required dependencies:
   ```bash
   pip install -r requirements.txt
   ```

2. Run the application:
   ```bash
   streamlit run app.py
   ```

## Security Notes

- The `config_local.py` file is ignored by Git to prevent accidentally committing sensitive credentials
- Always use environment variables in production environments
- Never commit database credentials to version control

## Files Structure

- `app.py` - Main Streamlit application
- `db_connection.py` - Database connection and query functions
- `config.py` - Configuration management
- `config_template.py` - Template for database configuration
- `config_local.py` - Local database configuration (ignored by Git)
- `requirements.txt` - Python dependencies 