FROM python:3.12-slim

WORKDIR /app
COPY pyproject.toml README.md ./
COPY civiljobs ./civiljobs
COPY feed ./feed
RUN pip install --no-cache-dir .

# Point the server at your repo's hourly feed so it never has to scrape itself:
#   CIVILJOBS_FEED_URL=https://raw.githubusercontent.com/<you>/<repo>/main/feed/jobs.json
#   CIVILJOBS_API_TOKEN=<long random string>
ENV PORT=8000
EXPOSE 8000
CMD ["sh", "-c", "civiljobs serve --host 0.0.0.0 --port ${PORT}"]
