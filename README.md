# Gmail Email Processing Backend

A FastAPI-based backend service for intelligent Gmail email processing with AI-powered categorization and summarization using Google Gemini AI.

## Setup

1. Install dependencies:
```bash
poetry install
```

2. Run the development server:
```bash
poetry run python main.py
```

Or using uvicorn directly:
```bash
poetry run uvicorn main:app --reload
```

## API Documentation

Once the server is running, visit:
- API docs: http://localhost:8000/docs
- ReDoc: http://localhost:8000/redoc 