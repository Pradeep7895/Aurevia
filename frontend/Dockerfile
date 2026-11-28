# Development image: runs the Vite dev server.
FROM node:24-alpine

RUN corepack enable
WORKDIR /app

COPY package.json pnpm-lock.yaml ./
RUN pnpm install --frozen-lockfile

COPY . .

RUN chown -R node:node /app
USER node

EXPOSE 5173
CMD ["pnpm", "dev", "--host", "0.0.0.0"]
