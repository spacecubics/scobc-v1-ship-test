#!/bin/sh

RTC_PATH="/sys/class/rtc/rtc0/since_epoch"

PASS_COUNT=0
ERROR_COUNT=0

pass () {
    printf '\033[1;32mRTC:\033[0m %s (%d)\n' "$1" "$((++PASS_COUNT))"
}

error () {
    printf '\033[1;31mRTC: Error: %s (%d)\033[0m\n' "$1" "$((++ERROR_COUNT))"
}

hwclock -w
for i in $(seq 10)
do
    pass "$(cat "$RTC_PATH" 2>/dev/null)"
    sleep 1
done
