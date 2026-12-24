# Use official Python image
FROM python:3.12-slim

# Set environment variables
ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

# Install system dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    ffmpeg \
    && rm -rf /var/lib/apt/lists/*

# Set working directory
WORKDIR /app

# Copy requirements file from rmv-4.1 directory
COPY rmv-4.1/requirements.txt ./requirements.txt

# Install Python dependencies
RUN pip install --upgrade pip && \
    pip install -r requirements.txt

# Copy application code
COPY rmv-4.1/ .

# Create non-root user for security (used at runtime by entrypoint)
RUN useradd -m appuser && \
    mkdir -p /data /data/uploads /data/wa_backups && \
    chown -R appuser:appuser /app /data

# Copy entrypoint script
COPY docker-entrypoint.sh /docker-entrypoint.sh
RUN chmod +x /docker-entrypoint.sh

# Expose port
EXPOSE 5000

# Define environment variables (can be overridden at runtime)
ENV DATA_DIR=/data
ENV DATABASE_URL=sqlite:////data/rmfacilities.db
ENV PORT=5000

# Command to run the application
ENTRYPOINT ["/docker-entrypoint.sh"]