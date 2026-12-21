FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && mkdir /state && chown 1000:1000 /state
COPY publisher.py .
USER 1000
CMD ["python","-u","publisher.py"]
