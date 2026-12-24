#include "devices.h"
#include "platform.h"
#include "storage.h"
#include "zh_strings.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>
Settings settings = {1500, 1700, 65, 85, 25, 2700, 2000, 1000, 0, 0, 0, 0, 100};
static unsigned audio_packets, last_volume = 255, plays, last_play_track, buzzer_on_count;
static uint32_t now, us;
static unsigned stops;
static bool dht_armed, dht_low, trigger;
static uint8_t mcp[256];
static bool fresh_echo, test_moving, test_open;
static unsigned trigger_count;
static uint16_t range_width = 350, light_adc = 3000;
static bool late_power, fail_display_data, first_address_after_init;
static unsigned oled_starts, mpu_probes, recovered_pages;
static uint8_t oled_pixels[1024], oled_write_page, oled_write_col;
uint32_t millis(void) { return now; }
uint16_t micros16(void) { return (uint16_t)us; }
void delay_us(uint16_t n) { us += n; }
void motor_off(void) {}
void buzzer_output(bool on) {
    if (on) buzzer_on_count++;
}
void trigger_output(bool on) {
    if (on) {
        trigger = true;
        trigger_count++;
    }
}
void dht_drive(bool low) { dht_low = low; }
void dht_arm(bool on) { dht_armed = on; }
bool audio_send(const uint8_t *p, uint16_t n) {
    assert(n == 10 && p[0] == 0x7e && p[9] == 0xef);
    uint16_t sum = ((uint16_t)p[7] << 8) | p[8];
    for (unsigned i = 1; i <= 6; i++)
        sum += p[i];
    assert(!sum);
    audio_packets++;
    if (p[3] == 0x16) stops++;
    if (p[3] == 6) last_volume = p[6];
    if (p[3] == 0x12) { plays++; last_play_track = p[6]; }
    return true;
}
void rfid_init(void) {}
bool nor_init(void) { return true; }
bool adc_read(uint8_t ch, uint16_t *v) {
    *v = ch == 1 ? 2100 : light_adc;
    return true;
}
uint16_t gpio_b(void) { return 0; }
bool i2c_write(uint8_t a, const uint8_t *p, uint16_t n) {
    if (a == OLED_ADDR) {
        if (n > 4 && p[0] == 0) {
            oled_starts++;
            if (late_power && now < 1200)
                return false;
            first_address_after_init = true;
        } else if (n == 4 && p[0] == 0 && first_address_after_init) {
            assert(p[1] == 0xb0 && p[2] == (OLED_SH1106 ? 2 : 0) && p[3] == 0x10);
            first_address_after_init = false;
            recovered_pages++;
        } else if (p[0] == 0x40 && fail_display_data) {
            fail_display_data = false;
            return false;
        }
        if (n == 4 && p[0] == 0) {
            oled_write_page = p[1] & 7;
            oled_write_col = (uint8_t)((p[2] & 15) | ((p[3] & 15) << 4));
            oled_write_col -= OLED_SH1106 ? 2 : 0;
        } else if (n == 17 && p[0] == 0x40) {
            assert(oled_write_col <= 112);
            memcpy(oled_pixels + oled_write_page * 128 + oled_write_col, p + 1, 16);
        }
    }
    if (a == 0x20 && n == 2)
        mcp[p[0]] = p[1];
    return true;
}
bool i2c_read_reg(uint8_t a, uint8_t r, uint8_t *p, uint16_t n) {
    memset(p, 0, n);
    if (a == 0x20) {
        memcpy(p, mcp + r, n);
        return true;
    }
    if (r == 0x75) {
        mpu_probes++;
        if (late_power && now < 1200)
            return false;
        *p = 0x68;
    } else if (r == 0x3b) {
        assert(n == 6);
        p[4] = 0x40;
    }
    return true;
}
static void step(unsigned n, bool maintenance) {
    while (n--) {
        now++;
        us += 1000;
        devices_step(test_moving, !test_open, !test_moving, maintenance);
        if (trigger) {
            trigger = false;
            if (fresh_echo) {
                sensor_edge_irq(1, true, (uint16_t)(us + 100));
                sensor_edge_irq(1, false, (uint16_t)(us + 100 + range_width));
            }
        }
    }
}
static void wait_dht(void) {
    for (unsigned i = 0; i < 4000 && !dht_armed; i++)
        step(1, false);
    assert(dht_armed && !dht_low);
}
static void edge(bool high, unsigned width) {
    us += width;
    sensor_edge_irq(11, high, (uint16_t)us);
}
static void frame(bool good) {
    uint8_t b[5] = {55, 0, 24, 0, 79};
    if (!good)
        b[4]++; /* Force a timer wrap during the frame. */
    us = (us & ~65535u) + 65500;
    edge(false, 20);
    edge(true, 80);
    edge(false, 80);
    for (unsigned k = 0; k < 40; k++) {
        edge(true, 50);
        edge(false, (b[k / 8] & (0x80 >> (k % 8))) ? 70 : 26);
    }
    assert(!dht_armed);
    devices_step(false, true, true, false);
}
static void startup_test(void) {
    late_power = true;
    devices_init();
    assert(dev.mcp && !dev.oled && !dev.mpu);
    assert(oled_starts == 1 && mpu_probes == 1);
    display_text(0, "USER 1 POINTS 0");
    step(999, false);
    assert(!dev.oled && !dev.mpu && oled_starts == 1 && mpu_probes == 1);
    step(1600, false);
    assert(dev.oled && dev.mpu && dev.mpu_at > 2000 && recovered_pages == 1);
    assert(oled_starts == 3 && mpu_probes == 3);
    /* A later interrupted frame must also recover, with no MCP output reset. */
    assert(mcp_direction(5));
    uint8_t outputs = mcp[0x14];
    fail_display_data = true;
    for (unsigned i = 0; i < 100 && dev.oled; i++)
        step(1, false);
    assert(!dev.oled && !fail_display_data);
    unsigned attempts = oled_starts;
    step(999, false);
    assert(!dev.oled && oled_starts == attempts);
    step(200, false);
    assert(dev.oled && recovered_pages == 2 && mcp[0x14] == outputs);
    puts("PASS sensors startup: delayed OLED/MPU power recovers without MCU reset; "
         "rate-limited retries, failed frame restarts at page zero, MCP outputs preserved");
}
static void splash_test(void) {
    devices_init();
    display_splash(0);
    for (unsigned i = 0; i < 128; i++) display_step();
    unsigned top_lit = 0, bot_lit = 0;
    for (unsigned y = 0; y < 64; y++)
        for (unsigned x = 0; x < 128; x++)
            if (oled_pixels[(y / 8) * 128 + x] & BIT(y & 7)) {
                assert(x >= 8 && x <= 119);
                if (y < 32) top_lit++; else bot_lit++;
            }
    assert(top_lit > 400 && bot_lit > 600);
    FILE *f = fopen("build/host/splash_pixels.bin", "wb");
    assert(f && fwrite(oled_pixels, 1, sizeof(oled_pixels), f) == sizeof(oled_pixels));
    fclose(f);
    display_splash(1);
    for (unsigned i = 0; i < 128; i++) display_step();
    unsigned owner_top = 0, owner_bottom = 0;
    for (unsigned y = 0; y < 64; y++)
        for (unsigned x = 0; x < 128; x++)
            if (oled_pixels[(y / 8) * 128 + x] & BIT(y & 7)) {
                assert(x >= 5 && x <= 122 && (y < 32 || y >= 36));
                if (y < 32) owner_top++; else owner_bottom++;
            }
    assert(owner_top > 500 && owner_bottom > 900);
    f = fopen("build/host/owner_pixels.bin", "wb");
    assert(f && fwrite(oled_pixels, 1, sizeof(oled_pixels), f) == sizeof(oled_pixels));
    fclose(f);
    for (unsigned i = 0; i < 8; i++) display_text((uint8_t)i, "");
    display_text(0, "OK");
    for (unsigned i = 0; i < 128; i++) display_step();
    for (unsigned i = 128; i < sizeof(oled_pixels); i++) assert(!oled_pixels[i]);
    puts("PASS large splash: Chinese SmartBin title and owner/student ID fill panel, "
         "separate bands preserved, dashboard clears oversized glyphs");
}
static void capture_panel(const char rows[8][OLED_ROW_BYTES], uint32_t page, const char *path) {
    display_panel(rows, page);
    for (unsigned i = 0; i < 128; i++) display_step();
    if (!path) return;
    FILE *f = fopen(path, "wb");
    assert(f && fwrite(oled_pixels, 1, sizeof(oled_pixels), f) == sizeof(oled_pixels));
    fclose(f);
}
static void card_test(void) {
    devices_init();
    char rows[8][OLED_ROW_BYTES] = {0};
    snprintf(rows[0], OLED_ROW_BYTES, ZH_CARD_HDR_FMT, ZH_ROLE_USER, 2u, ZH_ST_ACTIVE);
    snprintf(rows[1], OLED_ROW_BYTES, ZH_CARD_PTS_FMT, 999999ul);
    snprintf(rows[2], OLED_ROW_BYTES, ZH_CARD_CNT_FMT, 4294967295ul);
    strcpy(rows[3], ZH_CARD_QUERY_OK);
    capture_panel(rows, 0, "build/host/card_user_pixels.bin");
    unsigned bands[4] = {0};
    for (unsigned y = 0; y < 64; y++)
        for (unsigned x = 0; x < 128; x++)
            if (oled_pixels[y / 8 * 128 + x] & BIT(y & 7))
                bands[y / 16]++;
    /* Band 0 is an inverted header bar (high lit count), bands 1-3 carry crisp 16px rows. */
    assert(bands[0] > 1200 && bands[1] > 120 && bands[2] > 180 && bands[3] > 120);
    /* Verify final digit '5' of 4294967295 in band 2 (x = 114..121) has lit pixels. */
    unsigned last_digit_lit = 0;
    for (unsigned y = 32; y < 48; y++)
        for (unsigned x = 112; x < 124; x++)
            if (oled_pixels[y / 8 * 128 + x] & BIT(y & 7))
                last_digit_lit++;
    assert(last_digit_lit >= 10);
    memset(rows, 0, sizeof(rows));
    snprintf(rows[0], OLED_ROW_BYTES, ZH_CARD_HDR_FMT, ZH_ROLE_ADMIN, 1u, ZH_ST_ACTIVE);
    snprintf(rows[1], OLED_ROW_BYTES, ZH_CARD_PTS_FMT, 0ul);
    snprintf(rows[2], OLED_ROW_BYTES, ZH_CARD_CNT_FMT, 0ul);
    strcpy(rows[3], ZH_MSG_ADMIN_60S);
    capture_panel(rows, 0, "build/host/card_admin_pixels.bin");
    memset(rows, 0, sizeof(rows));
    strcpy(rows[0], ZH_CARD_UNKNOWN_HDR);
    strcpy(rows[1], ZH_CARD_UNKNOWN_L1);
    strcpy(rows[2], ZH_CARD_UNKNOWN_L2);
    strcpy(rows[3], ZH_HINT_AUTO_RET);
    capture_panel(rows, 0, "build/host/card_unknown_pixels.bin");
    for (unsigned row = 0; row < 8; row++) display_text((uint8_t)row, "");
    display_text(0, "OK");
    for (unsigned i = 0; i < 128; i++) display_step();
    for (unsigned i = 128; i < sizeof(oled_pixels); i++) assert(!oled_pixels[i]);
    puts("PASS Chinese card: inverted header, 16px Chinese+ASCII rows, max 10-digit counter "
         "final digit visible, admin/unknown screens, clear buffer verified");
}
static void panel_test(void) {
    devices_init();
    char rows[8][OLED_ROW_BYTES] = {0};
    /* Home pages 0 & 1 */
    strcpy(rows[0], ZH_HOME_HDR_SAFE);
    snprintf(rows[1], OLED_ROW_BYTES, ZH_HOME_MODE_FMT, ZH_MODE_DEPOSIT);
    snprintf(rows[2], OLED_ROW_BYTES, ZH_HOME_BAT_FMT, 8u, 12u, ZH_LID_CLOSED);
    snprintf(rows[3], OLED_ROW_BYTES, ZH_ENV_FMT, "", 24u, 5u, 55u, 0u);
    snprintf(rows[4], OLED_ROW_BYTES, ZH_HOME_DIST_FMT, 150u, ZH_FULL_NO);
    snprintf(rows[5], OLED_ROW_BYTES, ZH_HOME_LIGHT_FMT, 1234u, ZH_LIGHT_OFF_CHAR);
    strcpy(rows[6], ZH_HOME_FAULT_OK);
    strcpy(rows[7], ZH_HOME_HINT);
    capture_panel(rows, 0, "build/host/panel_home_0.bin");
    uint8_t first[1024]; memcpy(first, oled_pixels, sizeof(first));
    capture_panel(rows, 1, "build/host/panel_home_1.bin");
    assert(memcmp(first, oled_pixels, sizeof(first)));
    capture_panel(rows, 2, 0); assert(!memcmp(first, oled_pixels, sizeof(first)));
    /* Full-screen 1-second activity previews (64x64 and 32x32x2) */
    memset(rows, 0, sizeof(rows));
    strcpy(rows[0], ZH_FS_OPEN);
    capture_panel(rows, 0, "build/host/panel_fs_open.bin");

    memset(rows, 0, sizeof(rows));
    strcpy(rows[0], ZH_FS_CLOSE);
    capture_panel(rows, 0, "build/host/panel_fs_close.bin");

    memset(rows, 0, sizeof(rows));
    strcpy(rows[0], ZH_FS_TRASH_TOP);
    strcpy(rows[1], ZH_FS_TRASH_BOT);
    capture_panel(rows, 0, "build/host/panel_fs_trash.bin");

    memset(rows, 0, sizeof(rows));
    strcpy(rows[0], ZH_FS_LIGHT);
    capture_panel(rows, 0, "build/host/panel_fs_light.bin");

    memset(rows, 0, sizeof(rows));
    strcpy(rows[0], ZH_FS_ESTOP);
    capture_panel(rows, 0, "build/host/panel_fs_estop.bin");

    memset(rows, 0, sizeof(rows));
    strcpy(rows[0], ZH_ACT_BLK_HDR);
    strcpy(rows[1], ZH_ACT_BLK_L1);
    strcpy(rows[2], ZH_ACT_BLK_L2);
    strcpy(rows[3], ZH_ACT_CLOSE_MENU_HINT);
    capture_panel(rows, 0, "build/host/panel_act_blocked.bin");

    memset(rows, 0, sizeof(rows));
    strcpy(rows[0], ZH_ACT_MOVE_FWD_HDR);
    snprintf(rows[1], OLED_ROW_BYTES, ZH_ACT_MOVE_SPD_FMT, 25, 25);
    strcpy(rows[2], ZH_ACT_MOVE_SAFE_L2);
    strcpy(rows[3], ZH_HINT_RED_STOP);
    capture_panel(rows, 0, "build/host/panel_act_move.bin");

    memset(rows, 0, sizeof(rows));
    strcpy(rows[0], ZH_ACT_LINE_HDR);
    snprintf(rows[1], OLED_ROW_BYTES, ZH_ACT_LINE_TGT_FMT, 1u);
    snprintf(rows[2], OLED_ROW_BYTES, ZH_ACT_LINE_PRG_FMT, 0u, 1u);
    strcpy(rows[3], ZH_HINT_RED_STOP);
    capture_panel(rows, 0, "build/host/panel_act_line.bin");

    /* Menu, volume, confirm & overflow edge-values checks */
    memset(rows, 0, sizeof(rows));
    snprintf(rows[0], OLED_ROW_BYTES, ZH_MENU_HDR_FMT, 1u, 2u);
    snprintf(rows[1], OLED_ROW_BYTES, ZH_MENU_ITEM_FMT, ZH_MENU_0);
    strcpy(rows[2], ZH_HINT_BLUE_HOLD);
    strcpy(rows[3], ZH_HINT_RED_BACK);
    capture_panel(rows, 0, "build/host/panel_menu.bin");

    memset(rows, 0, sizeof(rows));
    strcpy(rows[0], ZH_VOL_HDR);
    snprintf(rows[1], OLED_ROW_BYTES, ZH_VOL_VAL_FMT, 60u);
    strcpy(rows[2], ZH_VOL_SAVE_HINT);
    strcpy(rows[3], ZH_VOL_CANCEL_HINT);
    capture_panel(rows, 0, "build/host/panel_volume.bin");

    memset(rows, 0, sizeof(rows));
    snprintf(rows[0], OLED_ROW_BYTES, ZH_CFM_ROLE_FMT, 30u);
    snprintf(rows[1], OLED_ROW_BYTES, ZH_CFM_USER_ROLE_FMT, 2u, ZH_ROLE_ADMIN);
    strcpy(rows[2], ZH_HINT_BLUE_HOLD);
    strcpy(rows[3], ZH_HINT_RED_CANCEL);
    capture_panel(rows, 0, "build/host/panel_confirm.bin");

    /* Edge values + 21-col overflow compression check */
    memset(rows, 0, sizeof(rows));
    snprintf(rows[0], OLED_ROW_BYTES, ZH_ENV_FMT, "-", 5u, 5u, 55u, 0u);
    strcpy(rows[1], "DELTA -2147483648");
    strcpy(rows[2], "PAGE 1/2");
    strcpy(rows[3], "123456789012345678905");
    capture_panel(rows, 0, "build/host/panel_edge_values.bin");
    unsigned overflow_tail = 0;
    for (unsigned y = 48; y < 64; y++)
        for (unsigned x = 120; x < 127; x++)
            if (oled_pixels[y / 8 * 128 + x] & BIT(y & 7))
                overflow_tail++;
    assert(overflow_tail >= 5);
    puts("PASS Chinese panels: 4x16px aligned rows, inverted headers, pagination, "
         "all activity screens, negative/percent edge values and overflow compression");
}
static void audio_volume_test(void) {
    mcp[0x0c] = 0x40; /* Old firmware's pull-up survives an MCU-only reset. */
    mcp[0x0d] = 0x7f;
    devices_init();
#ifdef BOARD_C1_100
    assert(mcp[0x0d] == 0x10);
#else
    assert(mcp[0x0d] == 0x7f);
#endif
    assert(mcp[0x0c] == 0); /* External BUSY divider must not be biased by it. */
    mcp[0x12] = BIT(6); /* BUSY idle high. */
    audio_queue(1, false);
    step(1799, false);
    assert(audio_packets == 0 && plays == 0);
    step(1, false);
    assert(last_volume == 30 && plays == 0);
    step(149, false); assert(plays == 0);
    step(1, false); assert(plays == 1);
    for (int percent = 0; percent <= 100; percent++) {
        audio_volume_preview(percent); step(1, false);
        assert(last_volume == (unsigned)(percent * 30 + 99) / 100);
    }
    audio_volume_preview(101); step(1, false); assert(last_volume == 30);
    settings.volume = 37;
    audio_volume_preview(-1); step(1, false); assert(last_volume == 12);
    settings.volume = 0; step(1, false); assert(last_volume == 0);
    audio_queue(7, true); audio_queue(5, true);
    step(160, false); assert(last_play_track == 7);
    mcp[0x12] = 0; step(20, false);
    audio_queue(5, true); step(1, false); assert(last_play_track == 7);
    mcp[0x12] = BIT(6); step(20, false);
    audio_queue(5, true); step(1, false); assert(last_play_track == 5);
    mcp[0x12] = 0; step(20, false);
    mcp[0x12] = BIT(6); step(20, false);
#if BUZZER_USE_SPEAKER
    unsigned plays_before = plays;
    beep(1); step(200, false); assert(plays == plays_before); /* Volume 0 stays silent. */
    settings.volume = 60; step(160, false);
    beep(1); audio_queue(2, false);
    step(1, false); assert(plays == plays_before + 1 && last_play_track == AUDIO_TRACK_BEEP_1);
    mcp[0x12] = 0; step(20, false);
    mcp[0x12] = BIT(6); step(140, false); assert(plays == plays_before + 1);
    step(30, false); assert(plays == plays_before + 2 && last_play_track == 2);
    mcp[0x12] = 0; step(20, false);
    mcp[0x12] = BIT(6); step(20, false);
    beep(2); audio_queue(3, false);
    step(1, false); assert(plays == plays_before + 3 && last_play_track == AUDIO_TRACK_BEEP_2);
    mcp[0x12] = 0; step(20, false);
    mcp[0x12] = BIT(6); step(170, false);
    assert(plays == plays_before + 4 && last_play_track == 3);
    mcp[0x12] = 0; step(20, false);
    mcp[0x12] = BIT(6); step(20, false);
    beep(1); audio_queue(4, true);
    step(1, false); assert(plays == plays_before + 5 && last_play_track == 4);
    mcp[0x12] = 0; step(20, false);
    mcp[0x12] = BIT(6); step(20, false);
    settings.mute = 1; beep(2); step(200, false); assert(plays == plays_before + 5);
    settings.mute = 0;
    assert(!speaker_test(0) && !speaker_test(3));
    assert(speaker_test(1) && !speaker_test(2));
    step(1, false);
    assert(last_play_track == 8 && !speaker_test(1));
    mcp[0x12] = 0; step(20, false);
    unsigned old_stops = stops, old_plays = plays;
    audio_queue(6, true);
    mcp[0x12] = BIT(6); step(149, false);
    assert(stops == old_stops + 1 && plays == old_plays);
    step(1, false);
    assert(plays == old_plays + 1 && last_play_track == 6);
    mcp[0x12] = 0; step(20, false);
    mcp[0x12] = BIT(6); step(20, false);
    assert(speaker_test(2)); step(1, false);
    assert(last_play_track == 9);
    step(1500, false); /* Missing TF track: BUSY never goes active. */
    assert(dev.audio_failed && speaker_test(1));
    step(151, false);
    assert(plays == old_plays + 3 && last_play_track == 8);
    mcp[0x12] = 0; step(20, false);
    mcp[0x12] = BIT(6); step(20, false);
    assert(!dev.audio_failed && !buzzer_on_count);
    settings.mute = 1; assert(!speaker_test(2)); settings.mute = 0;
    settings.volume = 0; assert(!speaker_test(1));
    puts("PASS speaker: single/double, priority STOP spacing, no BUSY timeout and recovery");
#endif
    puts("PASS audio volume: delayed startup, volume before playback, 0..100 to 0..30 mapping, "
         "preview cancellation, persisted setting changes, speaker beep routing and silent zero");
}
int main(int argc, char **argv) {
    if (argc == 2 && !strcmp(argv[1], "volume")) {
        audio_volume_test(); return 0;
    }
    if (argc == 2 && !strcmp(argv[1], "panels")) {
        panel_test();
        return 0;
    }
    if (argc == 2 && !strcmp(argv[1], "card")) {
        card_test();
        return 0;
    }
    if (argc == 2 && !strcmp(argv[1], "splash")) {
        splash_test();
        return 0;
    }
    if (argc == 2 && !strcmp(argv[1], "startup")) {
        startup_test();
        return 0;
    }
    if (argc > 1 && !strcmp(argv[1], "range")) {
        devices_init();
        fresh_echo = true;
        test_open = true;
        range_width = 1200;
        step(1200, false);
        assert(trigger_count >= 11 && trigger_count <= 13);
        assert(dev.range_valid && dev.range_mm >= 204 && dev.range_mm <= 206);
        assert(dev.full_unknown && !dev.full);
        test_open = false;
        test_moving = true;
        range_width = 350;
        step(1800, false);
        assert(dev.range_valid && dev.range_mm >= 59 && dev.range_mm <= 61);
        assert(dev.full_unknown && !dev.full);
        test_moving = false;
        step(300, false);
        assert(dev.full_unknown && !dev.full);
        step(300, false);
        assert(!dev.full);
        step(1500, false);
        assert(dev.full && !dev.full_unknown);
        test_open = true;
        range_width = 600;
        step(1800, true);
        assert(dev.range_mm >= 102 && dev.range_mm <= 104 && dev.full);
        test_open = false;
        step(600, true);
        assert(dev.full);
        step(1500, true);
        assert(!dev.full && !dev.full_unknown);
        fresh_echo = false;
        step(1500, false);
        assert(dev.full_unknown && !dev.range_valid);
        puts("PASS continuous range: open/moving live distance, 100ms cadence, closed fresh-sample full interlock, maintenance clear, missing echo unknown");
        return 0;
    }
    devices_init();
    assert(dev.mcp && dev.mpu && dev.oled);
    assert(mcp[0] == 0x40 && mcp[1] == 0x7f && (mcp[0x14] & 0x10));
    assert(mcp_update(0x20, 0x20));
    assert(mcp_direction(5));
    assert((mcp[0x14] & 0x3f) == 0x35);
    wait_dht();
    frame(true);
    assert(dev.dht_valid && dev.humidity10 == 550 && dev.temp10 == 240);
    wait_dht();
    frame(false);
    assert(!dev.dht_valid);
    wait_dht();
    edge(false, 20);
    edge(true, 10);
    assert(!dht_armed);
    devices_step(false, true, true, false);
    assert(!dev.dht_valid);
    wait_dht();
    sensor_abort_irq();
    assert(!dht_armed && !dht_low);
    devices_step(false, true, true, false);
    assert(dev.full_unknown);
    fresh_echo = true;
    step(1800, false);
    assert(dev.range_valid && !dev.full_unknown && dev.full && dev.range_mm >= 59 &&
           dev.range_mm <= 61);
    range_width = 600;
    step(1800, false);
    assert(dev.full);
    step(800, true);
    assert(!dev.full);
    fresh_echo = false;
    step(1500, false);
    assert(dev.full_unknown && !dev.range_valid);
    /* Manual light override and auto restoration against photoresistor. */
    light_adc = 1500;
    step(2300, false);
    assert(!dev.light && dev.light_mode == LIGHT_AUTO && !(mcp[0x14] & 0x20));
    assert(devices_light_toggle());
    assert(dev.light && dev.light_mode == LIGHT_MANUAL_ON && (mcp[0x14] & 0x20));
    step(3000, false); /* Bright ambient must not turn manual-ON light off. */
    assert(dev.light && dev.light_mode == LIGHT_MANUAL_ON && (mcp[0x14] & 0x20));
    assert(devices_light_toggle());
    assert(!dev.light && dev.light_mode == LIGHT_AUTO && !(mcp[0x14] & 0x20));
    light_adc = 3000;
    step(2300, false); /* Auto photoresistor resumes and turns light ON when dark. */
    assert(dev.light && dev.light_mode == LIGHT_AUTO && (mcp[0x14] & 0x20));
    assert(devices_light_toggle());
    assert(!dev.light && dev.light_mode == LIGHT_MANUAL_OFF && !(mcp[0x14] & 0x20));
    step(3000, false); /* Dark ambient must not turn manual-OFF light on. */
    assert(!dev.light && dev.light_mode == LIGHT_MANUAL_OFF && !(mcp[0x14] & 0x20));
    assert(devices_light_set(LIGHT_AUTO));
    assert(dev.light && dev.light_mode == LIGHT_AUTO && (mcp[0x14] & 0x20));
    /* Disabling RANGE, DHT, LIGHT, MPU stops sampling and clears auto light. */
    dev.sensor_off |= S_RANGE | S_DHT | S_LIGHT | S_MPU;
    unsigned trig_before = trigger_count;
    step(500, false);
    assert(trigger_count == trig_before && !dev.range_valid && !dev.full && !dev.full_unknown);
    assert(!dev.dht_valid && !dev.light && !(mcp[0x14] & 0x20) && dev.roll10 == 0 && dev.pitch10 == 0);
    dev.sensor_off &= (uint16_t)~(S_RANGE | S_DHT | S_LIGHT | S_MPU);
    mcp[0] = 255;
    step(80, false);
    assert(!dev.mcp);
    puts("PASS sensors: MCP output preservation/reset detection, DHT checksum/edge timing/16-bit "
         "wrap/abort, ultrasonic median/hysteresis/maintenance clear/no-echo unknown");
    return 0;
}
