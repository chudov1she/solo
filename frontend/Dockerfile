# syntax=docker/dockerfile:1
FROM node:22-alpine AS base

WORKDIR /app

COPY package.json package-lock.json* yarn.lock* ./
RUN if [ -f package-lock.json ]; then npm ci; elif [ -f yarn.lock ]; then yarn install --frozen-lockfile; else npm install; fi

COPY . .

ENV NEXT_TELEMETRY_DISABLED=1
EXPOSE 3000

CMD ["sh", "-c", "mkdir -p data && if [ -f yarn.lock ]; then yarn prisma:generate && yarn prisma db push && yarn prisma:seed && yarn build && yarn start --hostname 0.0.0.0 --port 3000; else npm run prisma:generate && npx prisma db push && npm run prisma:seed && npm run build && npm run start -- --hostname 0.0.0.0 --port 3000; fi"]
