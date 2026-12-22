#!/bin/sh

set -eu

secret="/run/secrets/redis_password"

if [ ! -r "$secret" ]; then
    echo "Redis secret is not readable." >&2
    exit 1
fi

if [ "$(wc -c < "$secret")" -ne 64 ] ||
   ! grep -Eq '^[0-9a-f]{64}$' "$secret"; then
    echo "Invalid Redis secret format." >&2
    exit 1
fi

digest=$(sha256sum "$secret")
digest=${digest%% *}

umask 077

acl_file=$(mktemp /tmp/ctc-redis-acl.XXXXXX)

permissions='-@all +auth +ping +hello +select +client|setinfo'
permissions="$permissions +get +set +exists +del +ttl +pttl"
permissions="$permissions +expire +pexpire +incr +incrby"
permissions="$permissions +watch +unwatch +multi +exec +discard"

printf 'user default reset on #%s ~ctc:* resetchannels %s\n' \
    "$digest" "$permissions" > "$acl_file"

chmod 600 "$acl_file"

mv -f "$acl_file" /tmp/ctc-redis.acl

echo "Redis ACL initialized successfully."

exec redis-server /usr/local/etc/redis/redis.conf
