# Caddy с модулем DuckDNS: сертификат выпускается через DNS-запись, порты 80 и 443 не нужны.
FROM caddy:2.10-builder-alpine AS build
RUN xcaddy build --with github.com/caddy-dns/duckdns@v0.5.0

FROM caddy:2.10-alpine
COPY --from=build /usr/bin/caddy /usr/bin/caddy
COPY Caddyfile /etc/caddy/Caddyfile
