FROM nginx/nginx-prometheus-exporter:1.3.0 AS exporter
FROM alpine:3.20

COPY --from=exporter /usr/bin/nginx-prometheus-exporter /usr/bin/nginx-prometheus-exporter
EXPOSE 9113
ENTRYPOINT ["/usr/bin/nginx-prometheus-exporter"]
