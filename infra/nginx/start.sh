#!/bin/sh
set -eu

port="${CTC_ENGINE_PORT:?Missing Engine port}"

case "$port" in
    ''|*[!0-9]*)
        echo "Invalid Engine port." >&2
        exit 1
        ;;
esac

if [ "${#port}" -gt 5 ] || [ "$port" -lt 1 ] || [ "$port" -gt 65535 ]; then
    echo "Invalid Engine port." >&2
    exit 1
fi

umask 077

envsubst '$CTC_ENGINE_PORT' < /etc/nginx/ctc.conf.template > /tmp/ctc-nginx.conf

exec nginx -c /tmp/ctc-nginx.conf -g 'daemon off;'
