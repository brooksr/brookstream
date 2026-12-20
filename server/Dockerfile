# Built from the repository root (compose.yaml does this): the server plus the browser player's files.
FROM python:3.12-slim
# The server itself is standard-library Python; ffmpeg cuts ad-free copies and reads media durations and tags.
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY server/brookstream_server ./brookstream_server
COPY index.html library.js ranges.js detector.js hub.js demo.js ./web/
RUN useradd --system --uid 10001 brookstream && mkdir /data && chown brookstream /data
USER brookstream
ENV BROOKSTREAM_DATA=/data BROOKSTREAM_WEB=/app/web PYTHONUNBUFFERED=1
VOLUME /data
EXPOSE 8790
HEALTHCHECK --interval=1m --timeout=5s CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8790/api/ping', timeout=4)"
CMD ["python", "-m", "brookstream_server"]
