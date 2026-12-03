# N2SF 실습 환경 공통 이미지. 모든 서비스가 이 이미지 하나를 쓰고, 실행 명령만 다르다.
FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY backend ./backend
COPY config ./config
COPY lab ./lab
COPY testkit ./testkit
COPY pyproject.toml .
