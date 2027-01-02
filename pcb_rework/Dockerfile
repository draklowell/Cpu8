FROM kicad/kicad:9.0.7 AS data
USER root
ENV HOME=/root
COPY --from=schematics . /schematics
RUN mkdir /netlists \
 && printf '%s\n' /schematics/*/*.kicad_sch | xargs -P 4 -I{} sh -ec ' \
      export HOME="$(mktemp -d)"; \
      kicad-cli sch export netlist --format kicadsexpr \
        --output "/netlists/$(basename "$1" .kicad_sch).net" "$1"' _ {}
COPY tools /tools
ARG SCHEMATICS_REVISION=""
RUN python3 /tools/generate.py /schematics /netlists /data --revision "$SCHEMATICS_REVISION" \
 && python3 /tools/verify.py /schematics /data \
 && gzip -9 -k /data/*.json

FROM nginx:stable-alpine
RUN rm -rf /usr/share/nginx/html/*
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY site /usr/share/nginx/html
COPY --from=data /data /usr/share/nginx/html/data
RUN gzip -9 -k /usr/share/nginx/html/*.* && chmod -R a+rX /usr/share/nginx/html
EXPOSE 8080
HEALTHCHECK --interval=2m --timeout=3s --retries=3 CMD wget -q -O /dev/null http://127.0.0.1:8080/ || exit 1
