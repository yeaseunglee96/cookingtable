FROM python:3.12-slim
WORKDIR /app
COPY serve.py /app/serve.py
COPY output/ /app/report/
USER 65534:65534
EXPOSE 8080
CMD ["python", "-B", "/app/serve.py", "--directory", "/app/report", "--bind", "0.0.0.0", "--port", "8080"]
