#!/bin/sh

PASS_COUNT=0
ERROR_COUNT=0
MY_ADDR=10.30.0.123
GATEWAY_ADDR=10.30.0.1
SERVER_URL=https://www.spacecubics.com

pass () {
    printf '\033[1;32mEthernet:\033[0m %s (%d)\n' "$1" "$((++PASS_COUNT))"
}

error () {
    printf '\033[1;31mEthernet: Error: %s (%d)\033[0m\n' "$1" "$((++ERROR_COUNT))"
}

ip addr flush dev end0
ip addr add "$MY_ADDR"/24 dev end0
ip route add default via "$GATEWAY_ADDR" dev end0

for i in $(seq 1 10)
do
    if wget "$SERVER_URL" -O /dev/null -q --timeout=1 2> /dev/null; then
        pass "Test successful"
        exit 0
    fi

    sleep 1
done

error "Test failed"
