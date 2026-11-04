FROM node:22-bookworm-slim AS axe
WORKDIR /opt/axe
RUN npm init -y && npm install --save-exact axe-core@4.14.0
FROM python:3.12-slim
RUN pip install --no-cache-dir fastapi==0.115.12 uvicorn==0.34.2 playwright==1.63.0 && playwright install --with-deps chromium
RUN mv /root/.cache/ms-playwright /opt/browsers && chmod -R a+rX /opt/browsers
ENV PLAYWRIGHT_BROWSERS_PATH=/opt/browsers
RUN useradd --create-home --uid 1000 checker
COPY --from=axe /opt/axe/node_modules/axe-core/axe.min.js /opt/axe.min.js
WORKDIR /app
COPY main.py /app/main.py
COPY network_policy.py /app/network_policy.py
COPY journeys.py /app/journeys.py
COPY layout_probes.py /app/layout_probes.py
COPY runtime_limits.py /app/runtime_limits.py
USER checker
ENV HOME=/tmp PYTHONDONTWRITEBYTECODE=1
CMD ["uvicorn","main:app","--host","0.0.0.0","--port","9000"]
