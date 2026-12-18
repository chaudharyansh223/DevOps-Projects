FROM node:22-alpine AS stage1

WORKDIR /notes/backend/

COPY ./Notes-app-k8s-deploy/backend/server.js ./Notes-app-k8s-deploy/backend/db.js ./Notes-app-k8s-deploy/backend/redis.js .
COPY ./Notes-app-k8s-deploy/backend/package.json ./Notes-app-k8s-deploy/backend/package-lock.json .

RUN npm install

FROM node:22-alpine

WORKDIR /notes/backend/ 

COPY --from=stage1 /notes/backend/ .

CMD ["node", "server.js"]
