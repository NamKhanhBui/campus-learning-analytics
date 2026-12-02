FROM node:22-alpine AS deps
WORKDIR /app
COPY apps/analytics-web/package.json ./
RUN npm install --no-audit --no-fund

FROM node:22-alpine AS builder
WORKDIR /app
ARG NEXT_PUBLIC_ANALYTICS_API_URL=http://localhost:8001/api/v1
ARG NEXT_PUBLIC_LMS_API_URL=http://localhost:8000/api/v1
ENV NEXT_PUBLIC_ANALYTICS_API_URL=${NEXT_PUBLIC_ANALYTICS_API_URL} \
    NEXT_PUBLIC_LMS_API_URL=${NEXT_PUBLIC_LMS_API_URL}
COPY --from=deps /app/node_modules ./node_modules
COPY apps/analytics-web ./
RUN mkdir -p public && npm run build

FROM node:22-alpine AS runner
WORKDIR /app
ENV NODE_ENV=production PORT=3001 HOSTNAME=0.0.0.0
COPY --from=builder /app/public ./public
COPY --from=builder /app/.next/standalone ./
COPY --from=builder /app/.next/static ./.next/static
EXPOSE 3001
CMD ["node", "server.js"]
