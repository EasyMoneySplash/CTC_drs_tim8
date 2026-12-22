FROM node:24.14.1-bookworm-slim@sha256:b506e7321f176aae77317f99d67a24b272c1f09f1d10f1761f2773447d8da26c AS build

WORKDIR /app

COPY client/package.json client/package-lock.json client/.npmrc ./

RUN npm ci

COPY client/ ./

RUN npm run build

FROM nginx:stable-alpine@sha256:83cc137be6094da4a311e2882a048eb15d463ff06250f4c05dd611d27468bdce

COPY --from=build /app/dist/ /srv/ctc/

COPY infra/nginx/nginx.conf.template /etc/nginx/ctc.conf.template
COPY infra/nginx/start.sh /usr/local/bin/ctc-gateway-start.sh

USER 101:101

EXPOSE 8080

ENTRYPOINT ["/bin/sh", "/usr/local/bin/ctc-gateway-start.sh"]

CMD []
