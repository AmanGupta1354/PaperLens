FROM node:22-alpine AS build
WORKDIR /src
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
RUN npm run build

FROM nginx:1.30-alpine
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /src/dist /usr/share/nginx/html
COPY --from=licence LICENSE /usr/share/nginx/html/LICENSE.txt
LABEL org.opencontainers.image.title="PaperLens web" \
      org.opencontainers.image.description="The PaperLens website, which passes /api to the backend" \
      org.opencontainers.image.source="https://github.com/AmanGupta1354/PaperLens" \
      org.opencontainers.image.licenses="AGPL-3.0-only"
HEALTHCHECK --interval=15s --timeout=5s --start-period=10s --start-interval=1s \
    CMD ["wget", "-q", "--spider", "http://127.0.0.1/"]
