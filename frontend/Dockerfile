# Image giao diện Next.js cho Cloud Run — docs/deploy.md.
# Ngữ cảnh build = thư mục frontend/ (danh sách file được đưa vào: .dockerignore).
# Không có biến môi trường nào được "nướng" vào lúc build: địa chỉ backend, mã bí mật đọc lúc chạy.

FROM node:24.19.0-slim AS build
WORKDIR /app
ENV NEXT_TELEMETRY_DISABLED=1
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY . .
# Tải font Be Vietnam Pro / Noto Serif từ Google Fonts lúc build, đóng sẵn vào image
RUN npm run build

FROM node:24.19.0-slim
WORKDIR /app
ENV NODE_ENV=production \
    NEXT_TELEMETRY_DISABLED=1 \
    PORT=8080 \
    HOSTNAME=0.0.0.0
# output: "standalone" (next.config.ts): server.js + đúng các gói cần dùng, không có node_modules đầy đủ
COPY --from=build --chown=node:node /app/.next/standalone ./
COPY --from=build --chown=node:node /app/.next/static ./.next/static
USER node
EXPOSE 8080
CMD ["node", "server.js"]
