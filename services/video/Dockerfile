FROM node:22-slim

# ffmpeg: the post-pass that strips metadata, plus ffprobe. The libs are what headless Chrome needs on Debian.
# Chrome itself is NOT installed here: Remotion downloads its Chrome Headless Shell on the first render (or set
# REMOTION_BROWSER_EXECUTABLE), which keeps `docker compose up --build` fast and independent of the Chrome download.
RUN apt-get update \
 && apt-get install -y --no-install-recommends ffmpeg ca-certificates fonts-liberation \
      libnss3 libdbus-1-3 libatk1.0-0 libgbm-dev libasound2 libxrandr2 libxkbcommon-dev libxfixes3 \
      libxcomposite1 libxdamage1 libatk-bridge2.0-0 libpango-1.0-0 libcairo2 libcups2 \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci --omit=dev

COPY . .

EXPOSE 3100
CMD ["npm", "start"]
