FROM node:24-alpine
    
WORKDIR /app

COPY ./backend/package.json ./backend/package-lock.json ./

RUN npm install

COPY ./backend/server.js ./backend/db.js ./

CMD ["node", "server.js"]
