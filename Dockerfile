# Geospatial Applicant Screener - container image (Render, Railway, Fly.io, Cloud Run, Azure Container Apps, your own server)
FROM python:3.12-slim

RUN apt-get update \
    && apt-get install -y --no-install-recommends tesseract-ocr antiword \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .
RUN useradd --create-home appuser && chown -R appuser /app
USER appuser

ENV STREAMLIT_BROWSER_GATHER_USAGE_STATS=false \
    STREAMLIT_SERVER_HEADLESS=true
EXPOSE 8501

# Set EMPLOYER_INVITE_CODE, SCREENER_DB (on a mounted volume) and optionally ANTHROPIC_API_KEY as environment variables / platform secrets.
CMD ["sh", "-c", "streamlit run streamlit_app.py --server.address=0.0.0.0 --server.port=${PORT:-8501}"]
