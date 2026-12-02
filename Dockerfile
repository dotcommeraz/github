FROM python:3.12-slim
WORKDIR /app
COPY ytscore ./ytscore
ENV PORT=8000 PYTHONUNBUFFERED=1
EXPOSE 8000
USER nobody
CMD ["python", "-m", "ytscore.web"]
