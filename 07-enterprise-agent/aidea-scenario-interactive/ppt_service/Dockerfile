# AIDEA PPT renderer (private Cloud Run service). Generation needs Node only; LibreOffice is NOT included
# (visual QA runs offline via scripts/render_preview.sh).
FROM node:22-bookworm-slim
ENV NODE_ENV=production
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci --omit=dev --no-audit --no-fund
COPY . .
# Build-time guard: fail the build if any third-party (Deloitte-derived) asset made it into the image.
RUN ! (find / -xdev -iname '*deloitte*' -not -path '/proc/*' 2>/dev/null | grep -q .) \
 && ! grep -RIil --exclude-dir=node_modules --exclude=Dockerfile deloitte /app
USER node
ENV PORT=8080
EXPOSE 8080
CMD ["node", "server.cjs"]
