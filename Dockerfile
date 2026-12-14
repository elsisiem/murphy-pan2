FROM python:3.12-slim
RUN pip install --no-cache-dir fastapi "uvicorn[standard]" httpx pillow anthropic opencv-python-headless \
    imageio-ffmpeg sse-starlette qrcode python-multipart numpy
# The code uses absolute /home/hatem/pan2hack paths; mirror that layout in the image.
COPY home /home
WORKDIR /home/hatem/pan2hack/murphy
ENV PYTHONUNBUFFERED=1 MURPHY_SERVER=http://127.0.0.1:8080
EXPOSE 8080
CMD ["uvicorn", "server.app:app", "--host", "0.0.0.0", "--port", "8080", "--log-level", "warning"]
