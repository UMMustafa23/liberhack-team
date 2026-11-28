# Frontend: Next.js (среда за разработка).
# Build context: коренът на репото (вж. docker-compose.yml).
FROM node:22-alpine

ENV NEXT_TELEMETRY_DISABLED=1

WORKDIR /app

# Ако има package-lock.json — npm ci (възпроизводима инсталация), иначе npm install.
COPY frontend/package.json frontend/package-lock.json* ./
RUN if [ -f package-lock.json ]; then npm ci; else npm install; fi

COPY frontend/ .

# Образът node вече има потребител "node" (uid 1000).
# .next се създава предварително: иначе Docker създава точката на монтиране
# на volume-а frontend_next като root и next dev пада с EACCES.
RUN mkdir -p .next && chown -R node:node /app
USER node

EXPOSE 3000

CMD ["npm", "run", "dev", "--", "--hostname", "0.0.0.0", "--port", "3000"]
