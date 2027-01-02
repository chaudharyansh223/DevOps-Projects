FROM node:24-alpine AS stage-1
    
WORKDIR /app

COPY ./backend/package.json ./backend/package-lock.json .

RUN npm install

COPY ./backend/server.js .

FROM alpine:latest
 
WORKDIR /app

COPY --from=stage-1 .

CMD ["node", "server.js"]
