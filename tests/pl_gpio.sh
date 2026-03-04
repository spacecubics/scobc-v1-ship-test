#!/bin/sh

PL_GPIO_BASE=0x80000

pass () {
    printf '\033[1;32mPL GPIO:\033[0m %s\n' "$1"
}

error () {
    printf '\033[1;31mPL GPIO: Error: %s\033[0m\n' "$1"
}

pl_gpio_set    () {
    ADDR="$1"
    VALUE="$2"

    devmem "$ADDR" 32 "$VALUE"
}

pl_gpio_verify () {
    ADDR="$1"
    EXPECTED="$2"

    VAL="$(devmem "$ADDR" 32)"
    if [ "$VAL" = "$EXPECTED" ]; then
        pass "$ADDR = $VAL"
    else
        error "$ADDR = $VAL (expected $EXPECTED)"
    fi
}

## Versal PL UIO GPIO
### GPIO Port0 Set Direction to Output
pl_gpio_set    "${PL_GPIO_BASE}108" 0x000007FF
pl_gpio_verify "${PL_GPIO_BASE}108" 0x000007FF
pl_gpio_set    "${PL_GPIO_BASE}100" 0x00000000
pl_gpio_verify "${PL_GPIO_BASE}124" 0x00000000
### HDIO_302_L0/1P
pl_gpio_set    "${PL_GPIO_BASE}100" 0x00000001
pl_gpio_verify "${PL_GPIO_BASE}124" 0x00000001
### HDIO_302_L0/1N
pl_gpio_set    "${PL_GPIO_BASE}100" 0x00000002
pl_gpio_verify "${PL_GPIO_BASE}124" 0x00000002
### HDIO_302_L2/3P
pl_gpio_set    "${PL_GPIO_BASE}100" 0x00000004
pl_gpio_verify "${PL_GPIO_BASE}124" 0x00000004
### HDIO_302_L2/3N
pl_gpio_set    "${PL_GPIO_BASE}100" 0x00000008
pl_gpio_verify "${PL_GPIO_BASE}124" 0x00000008
### HDIO_302_L4/5P
pl_gpio_set    "${PL_GPIO_BASE}100" 0x00000010
pl_gpio_verify "${PL_GPIO_BASE}124" 0x00000010
### HDIO_302_L4/5N
pl_gpio_set    "${PL_GPIO_BASE}100" 0x00000020
pl_gpio_verify "${PL_GPIO_BASE}124" 0x00000020
### HDIO_302_L6/7P
pl_gpio_set    "${PL_GPIO_BASE}100" 0x00000040
pl_gpio_verify "${PL_GPIO_BASE}124" 0x00000040
### HDIO_302_L6/7N
pl_gpio_set    "${PL_GPIO_BASE}100" 0x00000080
pl_gpio_verify "${PL_GPIO_BASE}124" 0x00000080
### HDIO_302_L8/9P
pl_gpio_set    "${PL_GPIO_BASE}100" 0x00000100
pl_gpio_verify "${PL_GPIO_BASE}124" 0x00000100
### HDIO_302_L8/9N
pl_gpio_set    "${PL_GPIO_BASE}100" 0x00000200
pl_gpio_verify "${PL_GPIO_BASE}124" 0x00000200
### HDIO_302_L10P/N
pl_gpio_set    "${PL_GPIO_BASE}100" 0x00000400
pl_gpio_verify "${PL_GPIO_BASE}124" 0x00000400
pl_gpio_set    "${PL_GPIO_BASE}100" 0x00000000
pl_gpio_verify "${PL_GPIO_BASE}124" 0x00000000

### GPIO Port2 Set Direction to Output
pl_gpio_set    "${PL_GPIO_BASE}148" 0x03FFFFFF
pl_gpio_verify "${PL_GPIO_BASE}148" 0x03FFFFFF
pl_gpio_set    "${PL_GPIO_BASE}140" 0x00000000
pl_gpio_verify "${PL_GPIO_BASE}164" 0x00000000
### XPIO_703_L6P/N
pl_gpio_set    "${PL_GPIO_BASE}140" 0x00000001
pl_gpio_verify "${PL_GPIO_BASE}164" 0x00000001
### XPIO_703_L9P/N
pl_gpio_set    "${PL_GPIO_BASE}140" 0x00000002
pl_gpio_verify "${PL_GPIO_BASE}164" 0x00000002
### XPIO_703_L0P/N
pl_gpio_set    "${PL_GPIO_BASE}140" 0x00000004
pl_gpio_verify "${PL_GPIO_BASE}164" 0x00000004
### XPIO_703_L1P/N
pl_gpio_set    "${PL_GPIO_BASE}140" 0x00000008
pl_gpio_verify "${PL_GPIO_BASE}164" 0x00000008
### XPIO_703_L2P/N
pl_gpio_set    "${PL_GPIO_BASE}140" 0x00000010
pl_gpio_verify "${PL_GPIO_BASE}164" 0x00000010
### XPIO_703_L3P/N
pl_gpio_set    "${PL_GPIO_BASE}140" 0x00000020
pl_gpio_verify "${PL_GPIO_BASE}164" 0x00000020
### XPIO_703_L4P/N
pl_gpio_set    "${PL_GPIO_BASE}140" 0x00000040
pl_gpio_verify "${PL_GPIO_BASE}164" 0x00000040
### XPIO_703_L7P/N
pl_gpio_set    "${PL_GPIO_BASE}140" 0x00000080
pl_gpio_verify "${PL_GPIO_BASE}164" 0x00000080
### XPIO_703_L8P/N
pl_gpio_set    "${PL_GPIO_BASE}140" 0x00000100
pl_gpio_verify "${PL_GPIO_BASE}164" 0x00000100
### XPIO_703_L10P/N
pl_gpio_set    "${PL_GPIO_BASE}140" 0x00000200
pl_gpio_verify "${PL_GPIO_BASE}164" 0x00000200
### XPIO_703_L11P/N
pl_gpio_set    "${PL_GPIO_BASE}140" 0x00000400
pl_gpio_verify "${PL_GPIO_BASE}164" 0x00000400
### XPIO_703_L5P/N
pl_gpio_set    "${PL_GPIO_BASE}140" 0x00000800
pl_gpio_verify "${PL_GPIO_BASE}164" 0x00000800
### XPIO_703_L13P/N
pl_gpio_set    "${PL_GPIO_BASE}140" 0x00001000
pl_gpio_verify "${PL_GPIO_BASE}164" 0x00001000
### XPIO_703_L14P/N
pl_gpio_set    "${PL_GPIO_BASE}140" 0x00002000
pl_gpio_verify "${PL_GPIO_BASE}164" 0x00002000
### XPIO_703_L15P/N
pl_gpio_set    "${PL_GPIO_BASE}140" 0x00004000
pl_gpio_verify "${PL_GPIO_BASE}164" 0x00004000
### XPIO_703_L16P/N
pl_gpio_set    "${PL_GPIO_BASE}140" 0x00008000
pl_gpio_verify "${PL_GPIO_BASE}164" 0x00008000
### XPIO_703_L17P/N
pl_gpio_set    "${PL_GPIO_BASE}140" 0x00010000
pl_gpio_verify "${PL_GPIO_BASE}164" 0x00010000
### XPIO_703_L18P/N
pl_gpio_set    "${PL_GPIO_BASE}140" 0x00020000
pl_gpio_verify "${PL_GPIO_BASE}164" 0x00020000
### XPIO_703_L19P/N
pl_gpio_set    "${PL_GPIO_BASE}140" 0x00040000
pl_gpio_verify "${PL_GPIO_BASE}164" 0x00040000
### XPIO_703_L20P/N
pl_gpio_set    "${PL_GPIO_BASE}140" 0x00080000
pl_gpio_verify "${PL_GPIO_BASE}164" 0x00080000
### XPIO_703_L21P/N
pl_gpio_set    "${PL_GPIO_BASE}140" 0x00100000
pl_gpio_verify "${PL_GPIO_BASE}164" 0x00100000
### XPIO_703_L22P/N
pl_gpio_set    "${PL_GPIO_BASE}140" 0x00200000
pl_gpio_verify "${PL_GPIO_BASE}164" 0x00200000
### XPIO_703_L23P/N
pl_gpio_set    "${PL_GPIO_BASE}140" 0x00400000
pl_gpio_verify "${PL_GPIO_BASE}164" 0x00400000
### XPIO_703_L24P/N
pl_gpio_set    "${PL_GPIO_BASE}140" 0x00800000
pl_gpio_verify "${PL_GPIO_BASE}164" 0x00800000
### XPIO_703_L25P/N
pl_gpio_set    "${PL_GPIO_BASE}140" 0x01000000
pl_gpio_verify "${PL_GPIO_BASE}164" 0x01000000
### XPIO_703_L26P/N
pl_gpio_set    "${PL_GPIO_BASE}140" 0x02000000
pl_gpio_verify "${PL_GPIO_BASE}164" 0x02000000
pl_gpio_set    "${PL_GPIO_BASE}140" 0x00000000
pl_gpio_verify "${PL_GPIO_BASE}164" 0x00000000

### GPIO Port4 [7/4/2/0] Set Direction to Output
pl_gpio_verify "${PL_GPIO_BASE}188" 0x00000095
pl_gpio_set    "${PL_GPIO_BASE}180" 0x00000080
pl_gpio_verify "${PL_GPIO_BASE}184" 0x00000000
### XPIO_702_L24P/N
pl_gpio_set    "${PL_GPIO_BASE}180" 0x00000081
pl_gpio_verify "${PL_GPIO_BASE}184" 0x00000003
### XPIO_702_L25P/N
pl_gpio_set    "${PL_GPIO_BASE}180" 0x00000084
pl_gpio_verify "${PL_GPIO_BASE}184" 0x0000000C
### XPIO_702_L26P/N
pl_gpio_set    "${PL_GPIO_BASE}180" 0x00000090
pl_gpio_verify "${PL_GPIO_BASE}184" 0x00000030
### Clock Output
pl_gpio_set    "${PL_GPIO_BASE}180" 0x00000080
