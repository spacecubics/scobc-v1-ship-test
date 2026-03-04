#!/bin/sh

DEV=/dev/mmcblk1
MNT=mnt/emmc

PASS_COUNT=0
ERROR_COUNT=0

pass () {
    printf '\033[1;32meMMC:\033[0m %s (%d)\n' "$1" "$((++PASS_COUNT))"
}

error () {
    printf '\033[1;31meMMC: Error: %s (%d)\033[0m\n' "$1" "$((++ERROR_COUNT))"
}

chip_num () {
    CHIP_NAME="$1"

    case "$CHIP_NAME" in
        LPD)
            CHIP_NAME="versal_gpio"
            ;;
        PMC)
            CHIP_NAME="pmc_gpio"
            ;;
        *)
            error "Unknown chip name: $CHIP_NAME"
            exit 1
            ;;
    esac

    gpiodetect | grep "$CHIP_NAME" | awk '{print $1}' | sed 's/gpiochip//g'
}

get_emmc_rst_n () {
    for i in $(seq 1 5)
    do
        VAL="$(mmc extcsd read "$DEV" 2> /dev/null | grep RST_N_FUNCTION | cut -d : -f 2 | xargs)"
        if [ -n "$VAL" ]; then
            echo "$VAL"
            return
        fi
        sleep 1
    done
}

enable_emmc_rst_n () {
    mmc hwreset enable "$DEV"
}

get_emmc_cache_ctrl () {
    for i in $(seq 1 5)
    do
        VAL="$(mmc extcsd read "$DEV" 2> /dev/null | grep CACHE_CTRL | cut -d : -f 2 | xargs)"
        if [ -n "$VAL" ]; then
            echo "$VAL"
            return
        fi
        sleep 1
    done
}

disable_emmc_rst_n () {
    mmc extcsd write 33 0x00 "$DEV"
}

reset_emmc_from_rst_n () {
    gpioset -c "$(chip_num PMC)" -t0 51=1
    sleep 1
    gpioset -c "$(chip_num PMC)" -t0 51=0
    sleep 1
    gpioset -c "$(chip_num PMC)" -t0 51=1
    sleep 1
}

make_partition () {
    fdisk "$DEV" << EOF > /dev/null 2>&1
n
p
1


t
1
b
w
EOF
    sync
    mkfs.vfat -F 32 "${DEV}p1" > /dev/null 2>&1
}

enable_emmc_rst_n
if [ "$(get_emmc_rst_n)" != "0x01" ]; then
    error "Failed to enable RST_N_FUNCTION"
    exit 1
fi

disable_emmc_rst_n
if [ "$(get_emmc_cache_ctrl)" != "0x00" ]; then
    error "Failed to disable CACHE_CTRL"
    exit 1
fi

reset_emmc_from_rst_n

if [ "$(get_emmc_rst_n)" != "0x01" ]; then
    error "Failed to reset eMMC from RST_N_FUNCTION"
    exit 1
fi

pass "RST_N_FUNCTION enabled and verified"

if [ ! -e "$DEV"p1 ]; then
    make_partition
    if [ ! -e "$DEV"p1 ]; then
        error "Failed to create a partition"
        exit 1
    fi
fi

mkdir -p "$MNT"

for i in $(seq 1)
do
    if ! mount "${DEV}p1" "$MNT" 2>/dev/null; then
        error "Failed to mount $DEV"
        sleep 1
        continue
    fi

    dd if=/dev/urandom of=/tmp/emmctest.bin bs=1M count=50 2>/dev/null

    if ! cp /tmp/emmctest.bin "$MNT/emmctest.bin" 2>/dev/null; then
        error "Failed to write to device"
        umount "$MNT" > /dev/null 2>&1
        sleep 1
        continue
    fi

    if ! cmp /tmp/emmctest.bin "$MNT/emmctest.bin" > /dev/null 2>&1; then
        error "Data verification failed"
        umount "$MNT" > /dev/null 2>&1
        sleep 1
        continue
    fi

    rm /tmp/emmctest.bin
    umount "$MNT" > /dev/null 2>&1
    pass "Test successful"
done
