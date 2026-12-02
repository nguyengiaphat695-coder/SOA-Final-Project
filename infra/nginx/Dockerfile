FROM nginx:1.27-alpine

RUN rm -f /etc/nginx/conf.d/default.conf
COPY infra/nginx/nginx.conf /etc/nginx/conf.d/default.conf
COPY frontend /usr/share/nginx/html
COPY shared/bookstore_shared/administrative_units.json /usr/share/nginx/html/assets/administrative-units.json

EXPOSE 80
