#!/bin/sh

pass () {
    printf '\033[1;32mGPIO:\033[0m %s\n' "$1"
}

error () {
    printf '\033[1;31mGPIO: Error: %s\033[0m\n' "$1"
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

_gpioset () {
    BANK="$1"
    shift

    killall gpioset 2>/dev/null
    gpioset -c "$(chip_num "$BANK")" -t0 "$@"
}

_gpioget () {
    BANK="$1"
    PIN="$2"

    gpioget --numeric -c "$(chip_num "$BANK")" "$PIN"
}

gpio_loopback_test () {
    CHIP="$1"
    shift

    OUT_LIST=""
    IN_LIST=""
    while [ "$#" -gt 0 ]
    do
        OUT_LIST="$OUT_LIST $1"
        IN_LIST="$IN_LIST $2"
        shift
        shift
    done

    for OUT_VAL in 0 1
    do
        _OUT_VAL="$OUT_VAL"
        GPIOSET_ARGS=""
        for OUT in $OUT_LIST
        do
            GPIOSET_ARGS="$GPIOSET_ARGS ${OUT}=${_OUT_VAL}"

            if [ "$_OUT_VAL" -eq 0 ]; then
                _OUT_VAL=1
            else
                _OUT_VAL=0
            fi
        done

        _gpioset "$CHIP" $GPIOSET_ARGS

        IN_VAL_EXPECTED="$OUT_VAL"
        for IN in $IN_LIST
        do
            if ! IN_VAL="$(_gpioget "$CHIP" "$IN" 2>/dev/null)"; then
                error "$CHIP: $IN = <error> (expected $IN_VAL_EXPECTED)"
            elif [ "$IN_VAL" -ne "$IN_VAL_EXPECTED" ]; then
                error "$CHIP: $IN = $IN_VAL (expected $IN_VAL_EXPECTED)"
            else
                pass "$CHIP: $IN = $IN_VAL"
            fi

            if [ "$IN_VAL_EXPECTED" -eq 0 ]; then
                IN_VAL_EXPECTED=1
            else
                IN_VAL_EXPECTED=0
            fi
        done
    done
}

echo gpio-restart > /sys/bus/platform/drivers/restart-gpio/unbind 2> /dev/null

gpio_loopback_test LPD 3 2 7 6 9 8 11 10
gpio_loopback_test PMC 6 8 9 10 11 28 37 12
