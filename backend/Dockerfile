FROM node:22-bookworm-slim AS ui_build
WORKDIR /opt/ui-build
RUN npm init -y && npm install --save-exact esbuild@0.25.12 react@19.0.0 react-dom@19.0.0 react-router-dom@7.5.3

FROM python:3.12-slim
COPY --from=ui_build /usr/local/bin/node /usr/local/bin/node
COPY --from=ui_build /opt/ui-build /opt/ui-build
COPY build-ui.cjs /opt/ui-build/build-ui.cjs
RUN apt-get update && apt-get install -y --no-install-recommends poppler-utils tesseract-ocr tesseract-ocr-eng tesseract-ocr-hin
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app ./app
COPY alembic.ini ./alembic.ini
COPY migrations ./migrations
CMD ["sh", "-c", "alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port 8000"]
