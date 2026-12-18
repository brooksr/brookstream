FROM python:3.12-slim
# Standard library only: nothing to install.
WORKDIR /app
COPY brookstream_server ./brookstream_server
RUN useradd --system --uid 10001 brookstream && mkdir /data && chown brookstream /data
USER brookstream
ENV BROOKSTREAM_DATA=/data PYTHONUNBUFFERED=1
VOLUME /data
EXPOSE 8790
HEALTHCHECK --interval=1m --timeout=5s CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8790/api/ping', timeout=4)"
CMD ["python", "-m", "brookstream_server"]
