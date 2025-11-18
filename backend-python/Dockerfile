# Use an official Python base image
FROM python:3.11-slim

# Set environment variables
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    FLASK_RUN_HOST=0.0.0.0 \
    PIP_DEFAULT_TIMEOUT=120

# Set work directory
WORKDIR /app

# Install system dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    ffmpeg \
    build-essential \
    gfortran \
    && apt-get clean \
    && rm -rf /var/lib/apt/lists/*

# Copy dependency files
COPY requirements.txt .

# Upgrade pip tooling first (important for large wheels like scipy)
RUN pip install --upgrade pip setuptools wheel

# Install Python dependencies with increased timeout and mirror fallback
RUN pip install --no-cache-dir -i https://pypi.org/simple -r requirements.txt

# Copy the project files
COPY . .

# Default command
CMD ["python", "-m", "app"]
