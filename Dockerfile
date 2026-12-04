FROM python:3.13.5-slim-bookworm
WORKDIR /app
ENV PYTHONPATH=/app/src PYTHONDONTWRITEBYTECODE=1
COPY src ./src
COPY tests ./tests
COPY config ./config
COPY eval ./eval
RUN python -m unittest discover -s tests
CMD ["python", "-m", "voiceaudit", "demo"]
