#include "devices.h"
#include "platform.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>

Devices dev;
static uint32_t now, jedec;
static uint8_t status_reg, memory[16u * 1024u * 1024u];
static bool status_failure;
static unsigned spi_calls, writes, erases;

uint32_t millis(void) { return now; }

bool spi_transfer(bool flash, const uint8_t *tx, uint8_t *rx, uint16_t n) {
    assert(flash && tx && n);
    spi_calls++;
    if (rx)
        memset(rx, 0, n);
    switch (tx[0]) {
    case 0x9f:
        assert(n == 4 && rx);
        rx[1] = (uint8_t)(jedec >> 16);
        rx[2] = (uint8_t)(jedec >> 8);
        rx[3] = (uint8_t)jedec;
        return true;
    case 0x05:
        assert(n == 2 && rx);
        if (status_failure)
            return false;
        rx[1] = status_reg;
        return true;
    case 0x06:
        assert(n == 1 && !(status_reg & 1));
        status_reg |= 2;
        return true;
    case 0x03:
    case 0x02:
    case 0x20: {
        assert(n >= 4);
        uint32_t a = ((uint32_t)tx[1] << 16) | ((uint32_t)tx[2] << 8) | tx[3];
        if (tx[0] == 0x03) {
            assert(rx && a + n - 4 <= sizeof(memory));
            memcpy(rx + 4, memory + a, n - 4);
        } else {
            assert((status_reg & 3) == 2);
            if (tx[0] == 0x02) {
                assert(n > 4 && n <= 260 && (a & 255) + n - 4 <= 256);
                assert(a + n - 4 <= sizeof(memory));
                for (unsigned i = 4; i < n; i++)
                    memory[a + i - 4] &= tx[i];
                writes++;
            } else {
                assert(n == 4 && !(a & 4095) && a + 4096 <= sizeof(memory));
                memset(memory + a, 255, 4096);
                erases++;
            }
            status_reg = 1; /* WIP set, WEL cleared after the operation. */
        }
        return true;
    }
    default:
        assert(!"unexpected NOR instruction");
        return false;
    }
}

static void select_id(uint32_t id) {
    jedec = id;
    now = 0;
    status_reg = 0;
    status_failure = false;
    spi_calls = writes = erases = 0;
}

int main(void) {
    for (unsigned density = 0x15; density <= 0x18; density++) {
        select_id(0xef4000u | density);
        assert(nor_init() && dev.jedec == jedec);
        assert(nor_capacity == (1u << density));
    }
    const uint32_t unknown[] = {0, 0xffffff, 0xef6017, 0xef4014, 0xef4019,
                                0x684016, 0x684018, 0x014017};
    uint8_t data[32], readback[32];
    for (unsigned i = 0; i < sizeof(unknown) / sizeof(unknown[0]); i++) {
        select_id(unknown[i]);
        assert(!nor_init() && dev.jedec == jedec && !nor_capacity);
        unsigned calls = spi_calls;
        assert(!nor_read(0, readback, 1));
        assert(!nor_program(0, data, 1));
        assert(!nor_erase(0));
        assert(spi_calls == calls && !writes && !erases);
    }
    select_id(0x684017);
    status_reg = 1;
    assert(!nor_init() && !nor_capacity);
    select_id(0x684017);
    status_failure = true;
    assert(!nor_init() && !nor_capacity);

    select_id(0x684017);
    assert(nor_init() && nor_capacity == 8388608u);
    memset(memory, 255, sizeof(memory));
    unsigned calls = spi_calls;
    assert(!nor_read(nor_capacity, readback, 1));
    assert(!nor_read(nor_capacity - 1, readback, 2));
    assert(!nor_read(0, readback, 257));
    assert(!nor_program(0, data, 0));
    assert(!nor_program(255, data, 2));
    assert(!nor_program(nor_capacity, data, 1));
    assert(!nor_erase(1) && !nor_erase(nor_capacity));
    assert(spi_calls == calls);
    for (unsigned i = 0; i < sizeof(data); i++)
        data[i] = (uint8_t)(i ^ 0xa5);
    assert(nor_program(256, data, sizeof(data)) && writes == 1);
    assert(nor_poll() == 0);
    status_reg = 0;
    assert(nor_poll() == 1);
    assert(nor_read(256, readback, sizeof(readback)));
    assert(!memcmp(data, readback, sizeof(data)));
    assert(nor_erase(0) && erases == 1 && nor_poll() == 0);
    status_reg = 0;
    assert(nor_poll() == 1);
    assert(nor_read(256, readback, sizeof(readback)));
    for (unsigned i = 0; i < sizeof(readback); i++)
        assert(readback[i] == 255);
    assert(nor_program(256, data, sizeof(data)));
    now += 21;
    assert(nor_poll() == -1);
    puts("PASS NOR: Winbond and exact Boya 684017 allowlist, failed-init lockout, capacity/page/sector "
         "bounds, write enable, program/readback, sector erase, BUSY and timeout");
    return 0;
}
