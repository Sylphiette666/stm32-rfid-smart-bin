#include "app.h"
#include "devices.h"
#include "platform.h"
#include "storage.h"
#include "zh_strings.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>
Devices dev;
volatile uint32_t irq_faults;
bool clock_ok = true;
uint32_t reset_cause;
static uint32_t now;
static uint16_t pa = BIT(12), pb = BIT(8), pwm_l, pwm_r, servo;
static uint8_t last_mcp_dir;
static uint8_t flash[0x13000];
static bool mcp_fail, refresh = true;
static unsigned nor_writes, nor_erases, init_notices;
static char oled_rows[8][OLED_ROW_BYTES];
static unsigned panel_draws;
static uint32_t panel_page;
static int volume_preview_level = -1;
static unsigned volume_prompts, beep_calls, last_beep_count;
static unsigned fault_prompts, full_prompts, low_prompts;
static char response[256];
static char bt_log[4096];
static size_t bt_len;
static void bt_clear(void) {
    bt_log[0] = 0;
    bt_len = 0;
}
#if BUZZER_USE_SPEAKER
static unsigned speaker_tests, test_tones;
static bool speaker_busy;
bool speaker_test(uint8_t n) {
    if (speaker_busy)
        return false;
    speaker_tests++;
    test_tones = n;
    return true;
}
#endif
uint32_t millis(void) { return now; }
uint16_t gpio_a(void) { return pa; }
uint16_t gpio_b(void) { return pb; }
void motor_off(void) { pwm_l = pwm_r = 0; }
bool motor_output(uint16_t l, uint16_t r) {
    uint16_t mask = (uint16_t)(BIT(13) | ((dev.sensor_off & S_COLL) ? 0u : BIT(12)));
    if (irq_faults || (pb & mask)) {
        motor_off();
        return false;
    }
    pwm_l = l;
    pwm_r = r;
    return true;
}
void servo_output(uint16_t n) { servo = n; }
bool clear_irq_faults(void) {
    uint16_t mask = (uint16_t)(BIT(13) | ((dev.sensor_off & S_COLL) ? 0u : BIT(12)));
    if (pb & mask)
        return false;
    irq_faults = 0;
    return true;
}
void clear_irq_bit(uint32_t bit) { irq_faults &= ~bit; }
bool serial_send(uint8_t p, const char *s) {
    snprintf(response, sizeof(response), "%s", s);
    if (p == 1) {
        size_t n = strlen(s);
        if (bt_len + n < sizeof(bt_log)) {
            memcpy(bt_log + bt_len, s, n + 1);
            bt_len += n;
        }
    }
    if (p == 0 && strstr(s, "INIT: WAIT READY, SCAN ADMIN"))
        init_notices++;
    return true;
}
bool serial_line(uint8_t p, char *s, uint16_t n) {
    (void)p;
    (void)s;
    (void)n;
    return false;
}
void watchdog_feed(void) {}
void rfid_step(void) {}
bool rfid_event(Uid *u) {
    (void)u;
    return false;
}
bool rfid_card_test(bool w, const uint8_t d[16]) {
    (void)w;
    (void)d;
    return true;
}
void beep(uint8_t n) {
    beep_calls++;
    last_beep_count = n;
}
void audio_queue(uint8_t n, bool p) {
    if (n == 7) volume_prompts++;
    if (n == 5) fault_prompts++;
    if (n == 4) full_prompts++;
    if (n == 6) low_prompts++;
    (void)n;
    (void)p;
}
void audio_volume_preview(int value) { volume_preview_level = value; }
void display_text(uint8_t row, const char *s) {
    assert(row < 8 && strlen(s) < OLED_ROW_BYTES);
    strcpy(oled_rows[row], s);
}
void display_splash(uint8_t page) {
    memset(oled_rows, 0, sizeof(oled_rows));
    strcpy(oled_rows[0], page ? ZH_OWNER_NAME : ZH_SPLASH_TOP);
    strcpy(oled_rows[4], page ? "3124001415" : ZH_SPLASH_BOT);
}
void display_panel(const char rows[8][OLED_ROW_BYTES], uint32_t page) {
    panel_draws++;
    panel_page = page;
    for (unsigned i = 0; i < 8; i++) display_text((uint8_t)i, rows[i]);
}
bool mcp_direction(uint8_t v) {
    if (mcp_fail) {
        dev.mcp = false;
        return false;
    }
    last_mcp_dir = v;
    return true;
}
static uint8_t line_raw_for(uint8_t active_mask) {
    return (uint8_t)(LINE_ACTIVE_HIGH ? (active_mask & 7u) : ((active_mask ^ 7u) & 7u));
}
bool devices_light_set(uint8_t mode) {
    if (mode > LIGHT_MANUAL_OFF || !dev.mcp || mcp_fail)
        return false;
    bool dark = LIGHT_DARK_HIGH ? dev.light_raw >= settings.light_on
                                : dev.light_raw <= settings.light_on;
    bool bright = LIGHT_DARK_HIGH ? dev.light_raw <= settings.light_off
                                  : dev.light_raw >= settings.light_off;
    dev.light_mode = mode;
    dev.light = mode == LIGHT_MANUAL_ON    ? true
                : mode == LIGHT_MANUAL_OFF ? false
                                           : (dev.light ? !bright : dark);
    return true;
}
bool devices_light_toggle(void) {
    if (!dev.mcp || mcp_fail)
        return false;
    bool dark = LIGHT_DARK_HIGH ? dev.light_raw >= settings.light_on
                                : dev.light_raw <= settings.light_on;
    bool bright = LIGHT_DARK_HIGH ? dev.light_raw <= settings.light_off
                                  : dev.light_raw >= settings.light_off;
    bool on = !dev.light;
    if (on)
        dev.light_mode =
            (dev.light_mode == LIGHT_MANUAL_OFF && !bright) ? LIGHT_AUTO : LIGHT_MANUAL_ON;
    else
        dev.light_mode =
            (dev.light_mode == LIGHT_MANUAL_ON && !dark) ? LIGHT_AUTO : LIGHT_MANUAL_OFF;
    dev.light = on;
    return true;
}
void devices_step(bool moving, bool lid, bool idle, bool maintenance) {
    (void)moving;
    (void)lid;
    (void)idle;
    (void)maintenance;
    if (refresh) {
        dev.mcp_at = dev.mpu_at = dev.adc_at = dev.range_at = now;
    }
}
bool nor_read(uint32_t a, void *p, uint16_t n) {
    assert(a + n <= sizeof(flash));
    memcpy(p, flash + a, n);
    return true;
}
bool nor_program(uint32_t a, const void *p, uint16_t n) {
    nor_writes++;
    assert((a & 255) + n <= 256);
    for (unsigned i = 0; i < n; i++)
        flash[a + i] &= ((const uint8_t *)p)[i];
    return true;
}
bool nor_erase(uint32_t a) {
    nor_erases++;
    memset(flash + a, 255, 4096);
    return true;
}
int nor_poll(void) { return 1; }
static void tick(unsigned ms) {
    while (ms--) {
        now++;
        safety_tick_irq();
        app_step();
    }
}
static void command(unsigned port, const char *s) {
    char b[128];
    strcpy(b, s);
    app_command((uint8_t)port, b);
}
static void commit(Transaction *t) {
    assert(storage_begin(t));
    while (store_state == STORE_BUSY)
        storage_step(true);
    bool ok;
    assert(storage_done(&ok) && ok);
}
static uint8_t idle_buttons(void) {
    return (uint8_t)(0x7f & ~(MODE_KEY_ACTIVE_HIGH ? BIT(5) : 0) &
                     ~(BACK_KEY_ACTIVE_HIGH ? BIT(6) : 0));
}
static int buttons_test(void) {
    memset(flash, 255, sizeof(flash));
    dev.nor = dev.mcp = dev.mpu = dev.adc_valid = dev.range_valid = true;
    dev.vbat_mv = 7400;
    dev.range_mm = 150;
    storage_init();
    while (store_state == STORE_LOADING)
        storage_step(true);
    assert(store_state == STORE_FRESH);
    const uint8_t idle = idle_buttons();
    const uint8_t both = idle ^ BIT(5) ^ BIT(6);
    dev.mcp_b = both;
    app_init();
    tick(4000);
    assert(!local_setup && store_state == STORE_FRESH && !nor_writes && !nor_erases);
    dev.mcp_b = idle;
    tick(80);
    dev.mcp_b = idle ^ BIT(5);
    tick(3500);
    assert(!local_setup && store_state == STORE_FRESH);
    dev.mcp_b = idle; tick(80);
    dev.mcp_b = idle ^ BIT(6);
    tick(3500);
    assert(!local_setup && store_state == STORE_FRESH);
    dev.mcp_b = idle; tick(80);
    refresh = false; tick(100);
    refresh = true; dev.mcp_b = both; tick(4000);
    assert(!local_setup && store_state == STORE_FRESH && !nor_writes && !nor_erases);
    dev.mcp_b = idle; tick(80);
    dev.mcp_b = both; tick(2900);
    assert(!local_setup && store_state == STORE_FRESH);
    tick(800);
    assert(local_setup && store_state == STORE_READY && init_notices == 1);
    unsigned erases = nor_erases;
    tick(5000);
    assert(init_notices == 1 && nor_erases == erases && !app.armed);
    puts("PASS buttons: configured polarity, boot-held/stale-input setup lockout, release qualification, "
         "single-key rejection, 3-second combo and one-shot initialization");
    return 0;
}
static int ui_test(void) {
    assert(!strcmp(oled_rows[0], ZH_SPLASH_TOP) && !strcmp(oled_rows[4], ZH_SPLASH_BOT));
    tick(800);
    assert(!strcmp(oled_rows[0], ZH_OWNER_NAME) && !strcmp(oled_rows[4], "3124001415"));
    tick(800);
    assert(!strcmp(oled_rows[0], ZH_HOME_HDR_SAFE) && !strcmp(oled_rows[3], ZH_ENV_NA));
    tick(3100);
    assert(panel_page % 2 == 1); /* Daily parameters rotate without a user action. */
    command(0, "MODE QUERY");
    users[1].points = 999999;
    users[1].count = 0xffffffffu;
    app_card(&users[1].uid);
    tick(250);
    assert(strstr(oled_rows[0], ZH_ROLE_USER) && strstr(oled_rows[0], "2") && panel_draws);
    assert(strstr(oled_rows[1], "999999"));
    assert(strstr(oled_rows[2], "4294967295"));
    assert(!strcmp(oled_rows[3], ZH_CARD_QUERY_OK) && !oled_rows[4][0]);
    /* Active lid state now takes priority over static card info. */
    app.lid = LID_HELD;
    app.hold_reason = HOLD_BEAM;
    tick(50);
    assert(!strcmp(oled_rows[0], ZH_ACT_BLK_HDR));
    app.lid = LID_IDLE;
    app.hold_reason = HOLD_NONE;
    tick(6500);
    assert(!strcmp(oled_rows[0], ZH_HOME_HDR_SAFE));
    dev.mcp_b ^= BIT(5); tick(60);
    dev.mcp_b ^= BIT(5); tick(250);
    assert(strstr(oled_rows[0], "/26"));
    assert(!strcmp(oled_rows[2], ZH_HINT_BLUE_HOLD) && !strcmp(oled_rows[3], ZH_HINT_RED_BACK));
    for (unsigned i = 4; i < 8; i++) assert(!oled_rows[i][0]);
    tick(8500);
    assert(!strcmp(oled_rows[0], ZH_HOME_HDR_SAFE));
    app_card(&users[0].uid);
    tick(250);
    assert(strstr(oled_rows[0], ZH_ROLE_ADMIN) && strstr(oled_rows[3], "60"));
    command(0, "REGISTER");
    tick(7250);
    assert(!strcmp(oled_rows[0], ZH_REG_HDR) && !strcmp(oled_rows[1], ZH_REG_USER));
    Uid fresh = {4, {3, 4, 5, 6}};
    app_card(&fresh);
    tick(7250);
    assert(strstr(oled_rows[0], "23") || strstr(oled_rows[0], "22"));
    assert(strstr(oled_rows[1], "3:") && strstr(oled_rows[1], ZH_ROLE_NORMAL));
    assert(!strcmp(oled_rows[2], ZH_HINT_BLUE_HOLD) && !strcmp(oled_rows[3], ZH_HINT_RED_CANCEL));
    assert(panel_page == 0);
    for (unsigned i = 4; i < 8; i++) assert(!oled_rows[i][0]);
    command(0, "CONFIRM"); tick(300);
    assert(user_id(3) && !strcmp(oled_rows[0], ZH_NOTICE_OK_HDR));
    assert(!strcmp(oled_rows[1], ZH_MSG_COMMITTED));
    tick(6500);
    assert(!strcmp(oled_rows[0], ZH_HOME_HDR_SAFE));
    command(0, "REGISTER"); fresh.b[0] = 7;
    app_card(&fresh); tick(31000);
    assert(!strcmp(oled_rows[0], ZH_NOTICE_HDR));
    assert(!strcmp(oled_rows[1], ZH_MSG_CFM_EXPIRED) && !user_id(4));
    tick(6500);
    assert(!strcmp(oled_rows[0], ZH_HOME_HDR_SAFE));
    app_message("123456789012345678901 ABCDEFGHIJKLMNOPQRSTUVWXYZABCDEFGHIJKLMNO END");
    tick(250);
    char joined[180] = "";
    for (unsigned i = 1; i < 7; i++) strcat(joined, oled_rows[i]);
    assert(strstr(joined, "123456789012345678901"));
    assert(strstr(joined, "ABCDEFGHIJKLMNOPQRSTUVWXYZABCDEFGHIJKLMNO"));
    assert(strstr(joined, "END"));
    tick(2300);
    assert(panel_page == 1);
    tick(4250);
    assert(!strcmp(oled_rows[0], ZH_HOME_HDR_SAFE));
    dev.oled = false; app_ui_init(); tick(3500);
    assert(!strcmp(oled_rows[0], ZH_SPLASH_TOP) && !strcmp(oled_rows[4], ZH_SPLASH_BOT));
    dev.oled = true; tick(250); tick(500);
    assert(!strcmp(oled_rows[0], ZH_SPLASH_TOP) && !strcmp(oled_rows[4], ZH_SPLASH_BOT));
    tick(700);
    assert(!strcmp(oled_rows[0], ZH_OWNER_NAME) && !strcmp(oled_rows[4], "3124001415"));
    tick(800);
    assert(!strcmp(oled_rows[0], ZH_HOME_HDR_SAFE));
    puts("PASS OLED UI: Chinese splash/home/card/menu/register/confirm/notice, UTF-8 wrapping "
         "and automatic dashboard return");
    return 0;
}
static void knob(int direction);
static void knob_press(void);
static int activity_test(void) {
    tick(1600); /* Finish 2s splash. */
    assert(!strcmp(oled_rows[0], ZH_HOME_HDR_SAFE));
    /* 1. Rejected deposit shows specific Chinese reason (disarmed, then full, then low bat). */
    app_card(&users[1].uid);
    tick(50);
    assert(!strcmp(oled_rows[3], ZH_MSG_DEP_REJ_ARM));
    tick(6100);
    /* Hand over J21 while disarmed -> safety interlock refuses open & shows reject hint. */
    dev.mcp_b &= ~BIT(3);
    tick(350);
    assert(app.lid == LID_IDLE && !strcmp(oled_rows[0], ZH_ACT_NEAR_HDR));
    dev.mcp_b |= BIT(3);
    tick(2600);
    command(0, "ARM CONFIRM");
    tick(6100);
    dev.full = true;
    tick(50);
    assert(!strcmp(oled_rows[0], ZH_NOTICE_ERR_HDR) && strstr(oled_rows[1], ZH_FULL_YES));
    app_card(&users[1].uid);
    tick(50);
    assert(!strcmp(oled_rows[3], ZH_MSG_DEP_REJ_FULL));
    dev.full = false;
    dev.vbat_mv = 6800;
    app_card(&users[1].uid);
    tick(50);
    assert(!strcmp(oled_rows[3], ZH_MSG_DEP_REJ_BAT));
    dev.vbat_mv = 7400;
    tick(6500);
    /* 2. MODE_DEPOSIT without card swipe: waving J21 must NOT open lid, prompts to scan card. */
    assert(app.mode == MODE_DEPOSIT && !strcmp(oled_rows[0], ZH_HOME_HDR_ARM));
    dev.mcp_b &= ~BIT(3);
    tick(350);
    assert(app.lid == LID_IDLE && !app.deposit_armed && !strcmp(oled_rows[0], ZH_ACT_NEAR_HDR));
    assert(!strcmp(oled_rows[1], ZH_ACT_NEAR_DEP_L1));
    dev.mcp_b |= BIT(3);
    tick(2600);
    /* 3. MODE_DEPOSIT: swipe valid user card -> verified wait -> wave J21 -> 1s OPEN ->
          trash drop +1 credit -> 1s TRASH -> hand leaves J21 -> 1s CLOSE -> home. */
    app_card(&users[1].uid);
    tick(20);
    assert(app.lid == LID_IDLE && app.deposit_armed && !strcmp(oled_rows[3], ZH_MSG_WAVE_TO_OPEN));
    dev.mcp_b &= ~BIT(3); /* Hand approaches J21 (active-low). */
    tick(350);
    assert(app.lid == LID_OPENING && !app.deposit_armed && !strcmp(oled_rows[0], ZH_FS_OPEN));
    pb |= BIT(14);
    tick(1050); /* Past 1s -> 1s OPEN popup closes and returns cleanly to home. */
    assert(!strcmp(oled_rows[0], ZH_HOME_HDR_ARM));
    tick(450); /* Wait into LID_WAIT past 200ms beam_ready. */
    assert(app.lid == LID_WAIT);
    pa &= ~BIT(12); tick(50);
    assert(!strcmp(oled_rows[0], ZH_FS_TRASH_TOP) && !strcmp(oled_rows[1], ZH_FS_TRASH_BOT));
    pa |= BIT(12); tick(150);
    assert(app.lid == LID_DELAY && app.deposit_ok && users[1].points == 1);
    assert(!strcmp(oled_rows[0], ZH_FS_TRASH_TOP));
    tick(1050);
    assert(!strcmp(oled_rows[0], ZH_HOME_HDR_ARM));
    /* Lid stays open while hand is still at J21; closes 2s after hand leaves. */
    tick(2200);
    assert(app.lid == LID_DELAY);
    dev.mcp_b |= BIT(3);
    tick(2100);
    assert(app.lid == LID_CLOSING && !strcmp(oled_rows[0], ZH_FS_CLOSE));
    pb &= ~BIT(14);
    tick(1050);
    assert(!strcmp(oled_rows[0], ZH_HOME_HDR_ARM));
    tick(700);
    assert(app.lid == LID_IDLE && !strcmp(oled_rows[0], ZH_HOME_HDR_ARM));
    /* Card-armed window expires cleanly after 15s if user does not wave. */
    app_card(&users[1].uid);
    tick(20);
    assert(app.deposit_armed);
    tick(15100);
    assert(!app.deposit_armed && app.lid == LID_IDLE && !strcmp(oled_rows[0], ZH_HOME_HDR_ARM));
    /* 4. MODE_CONVENIENCE: direct J21 hand wave opens without card; beam block mid-close holds. */
    command(0, "MODE CONVENIENCE"); tick(50);
    dev.mcp_b &= ~BIT(3); tick(350);
    assert(app.lid == LID_OPENING && !strcmp(oled_rows[0], ZH_FS_OPEN));
    pb |= BIT(14); tick(1250);
    assert(app.lid == LID_WAIT);
    dev.mcp_b |= BIT(3); tick(2100);
    assert(app.lid == LID_CLOSING && !strcmp(oled_rows[0], ZH_FS_CLOSE));
    pa &= ~BIT(12); tick(10);
    assert(app.lid == LID_HELD && !strcmp(oled_rows[0], ZH_FS_TRASH_TOP));
    tick(1050);
    assert(!strcmp(oled_rows[0], ZH_ACT_BLK_HDR));
    pa |= BIT(12); tick(20);
    command(0, "CLOSE"); tick(10);
    assert(app.lid == LID_CLOSING && !strcmp(oled_rows[0], ZH_FS_CLOSE));
    pb &= ~BIT(14); tick(1400);
    assert(app.lid == LID_IDLE && !strcmp(oled_rows[0], ZH_HOME_HDR_ARM));
    command(0, "MODE DEPOSIT"); tick(6100);
    /* 5. Idle chute F3 beam pass -> 1s fullscreen TRASH -> home. */
    pa &= ~BIT(12); tick(60); pa |= BIT(12); tick(20);
    assert(!strcmp(oled_rows[0], ZH_FS_TRASH_TOP) && !strcmp(oled_rows[1], ZH_FS_TRASH_BOT));
    tick(1050);
    assert(!strcmp(oled_rows[0], ZH_HOME_HDR_ARM));
    /* 6. Photoresistor turns white LED ON -> 1s fullscreen LIGHT -> home; OFF stays silent. */
    dev.light = true; tick(20);
    assert(!strcmp(oled_rows[0], ZH_FS_LIGHT) && !oled_rows[1][0]);
    tick(1050);
    assert(!strcmp(oled_rows[0], ZH_HOME_HDR_ARM));
    dev.light = false; tick(20);
    assert(!strcmp(oled_rows[0], ZH_HOME_HDR_ARM));
    /* 7. Emergency stop pressed -> 1s fullscreen ESTOP -> home (even on second press);
          wheels stay strictly locked, while arming & opening/closing lid remain allowed. */
    pb |= BIT(13); irq_faults |= F_ESTOP; tick(20);
    assert(!strcmp(oled_rows[0], ZH_FS_ESTOP) && !oled_rows[1][0]);
    tick(1050);
    assert(!strcmp(oled_rows[0], ZH_HOME_HDR_ARM));
    pb &= ~BIT(13); tick(50);
    pb |= BIT(13); tick(20);
    assert(!strcmp(oled_rows[0], ZH_FS_ESTOP));
    tick(1050);
    /* Re-arm under E-stop succeeds for lid, wheels still cannot move. */
    app.armed = false;
    command(0, "ARM CONFIRM");
    assert(app.armed);
    command(0, "MODE MANUAL"); command(1, "MOVE F 25"); tick(150);
    assert(!pwm_l && !pwm_r && !app.moving);
    command(0, "MODE DEPOSIT"); tick(550);
    app_card(&users[1].uid); tick(20);
    assert(app.deposit_armed && app.lid == LID_IDLE);
    dev.mcp_b &= ~BIT(3); tick(350);
    assert(app.lid == LID_OPENING && !strcmp(oled_rows[0], ZH_FS_OPEN));
    pb |= BIT(14); tick(1450);
    assert(app.lid == LID_WAIT);
    pa &= ~BIT(12); tick(50); pa |= BIT(12); tick(150);
    assert(app.lid == LID_DELAY && users[1].points == 2);
    dev.mcp_b |= BIT(3); tick(2100);
    assert(app.lid == LID_CLOSING && !strcmp(oled_rows[0], ZH_FS_CLOSE));
    pb &= ~BIT(14); tick(1400);
    assert(app.lid == LID_IDLE && !pwm_l && !pwm_r);
    pb &= ~BIT(13); command(0, "CLEAR"); tick(50);
    /* 8. Manual driving direction & collision alert. */
    command(0, "MODE MANUAL"); tick(50);
    command(1, "MOVE F 25"); tick(150);
    assert(!strcmp(oled_rows[0], ZH_ACT_MOVE_FWD_HDR));
    command(1, "MOVE L 20"); tick(20);
    assert(!strcmp(oled_rows[0], ZH_ACT_MOVE_LEFT_HDR));
    pb |= BIT(12); irq_faults |= F_COLLISION; tick(20);
    assert(!strcmp(oled_rows[0], ZH_FLT_ALERT_COLL_HDR));
    pb &= ~BIT(12); command(0, "CLEAR"); tick(3600);
    /* 9. Line following & arrival. */
    dev.mcp_b = (uint8_t)((dev.mcp_b & ~7u) | line_raw_for(2u));
    command(0, "LINE START 1"); tick(20);
    assert(app.mode == MODE_LINE && !strcmp(oled_rows[0], ZH_ACT_LINE_HDR));
    dev.mcp_b = (uint8_t)((dev.mcp_b & ~7u) | line_raw_for(7u));
    tick(120);
    assert(app.mode == MODE_DEPOSIT && !strcmp(oled_rows[0], ZH_ACT_ARRIVED_HDR));
    tick(6100);
    /* 10. Manual open/retrieve (even when bin is full or E-stop pressed):
           no auto-close, no points on beam pass, re-confirming or CLOSE closes cleanly. */
    dev.full = true;
    pb |= BIT(13); irq_faults |= F_ESTOP; tick(1050);
    command(0, "OPEN"); tick(20);
    assert(app.lid == LID_OPENING && app.manual_open && !strcmp(oled_rows[0], ZH_FS_OPEN));
    pb |= BIT(14); tick(1250);
    assert(app.lid == LID_WAIT && app.manual_open);
    /* Reach in across F3 beam and wait >12s: stays open, no points, no TRASH popup. */
    uint32_t pts_before = users[1].points;
    pa &= ~BIT(12); tick(60); pa |= BIT(12); tick(50);
    assert(strcmp(oled_rows[0], ZH_FS_TRASH_TOP) != 0);
    tick(12500);
    assert(app.lid == LID_WAIT && app.manual_open && users[1].points == pts_before);
    command(0, "CLOSE"); tick(20);
    assert(app.lid == LID_CLOSING && !app.manual_open && !strcmp(oled_rows[0], ZH_FS_CLOSE));
    pb &= ~BIT(14); tick(1400);
    assert(app.lid == LID_IDLE);
    dev.full = false; pb &= ~BIT(13); command(0, "CLEAR"); tick(50);
    /* 11. Manual light toggle (menu & serial) + 1s fullscreen LIGHT popup + auto restore. */
    dev.light_raw = 2000;
    dev.light = false;
    dev.light_mode = LIGHT_AUTO;
    command(0, "LIGHT ON"); tick(20);
    assert(dev.light && dev.light_mode == LIGHT_MANUAL_ON && !strcmp(oled_rows[0], ZH_FS_LIGHT));
    tick(1050);
    assert(!strcmp(oled_rows[0], ZH_HOME_HDR_ARM));
    command(0, "LIGHT"); tick(20);
    assert(!dev.light && dev.light_mode == LIGHT_AUTO);
    command(0, "LIGHT OFF"); tick(20);
    assert(!dev.light && dev.light_mode == LIGHT_MANUAL_OFF);
    command(0, "LIGHT AUTO"); tick(20);
    assert(!dev.light && dev.light_mode == LIGHT_AUTO);
    /* Physical knob CCW from home: 1 click -> 26/26 offline line-follow, 2 -> 25/26 light, 3 -> 24/26 open. */
    pb |= BIT(3) | BIT(4); tick(30);
    knob(-1);
    assert(strstr(oled_rows[0], "26/26") && strstr(oled_rows[1], ZH_MENU_25));
    /* Enter offline manual line-following debug UI, verify live sensors, blue swap toggle,
       PD diff-steer, zero-interrupt sharp turn, memory pivot spin + reverse sweep,
       straight oscillating sweep, 6s safety fallback, E-stop lockout, pause and red exit. */
    dev.mcp_b = (uint8_t)((dev.mcp_b & ~7u) | line_raw_for(1u)); /* L only */
    knob_press();
    assert(!strcmp(oled_rows[0], ZH_LINE_UI_IDLE));
    assert(app_line_sensors() == 1u && !app.line_swap && strstr(oled_rows[1], ZH_LINE_DIR_NORM));
    /* Short blue key in standby swaps L/R sensor order (1 -> 4) and toggles back. */
    dev.mcp_b ^= BIT(5); tick(40); dev.mcp_b ^= BIT(5); tick(40);
    assert(app.line_swap && app_line_sensors() == 4u && strstr(oled_rows[1], ZH_LINE_DIR_SWAP));
    dev.mcp_b ^= BIT(5); tick(40); dev.mcp_b ^= BIT(5); tick(40);
    assert(!app.line_swap && app_line_sensors() == 1u);
    dev.mcp_b = (uint8_t)((dev.mcp_b & ~7u) | line_raw_for(2u));
    uint8_t base0 = app.line_pwm;
    knob(1);
    assert(app.line_pwm == base0 + 5);
    /* Start manual continuous line following even if PB8 obstacle is low on C1. */
#if !OBSTACLE_USE_SENSOR
    pb &= ~BIT(8);
#endif
    knob_press();
    tick(250);
    assert(app.mode == MODE_LINE && app.line_free && app.moving && !app.line_searching);
    assert(!strcmp(oled_rows[0], ZH_LINE_UI_RUN));
#if MOTOR_SWAP_LR && MOTOR_LEFT_INVERT && !MOTOR_RIGHT_INVERT
    assert(last_mcp_dir == 0x09); /* Ch A (right) fwd = bit0, Ch B (left) fwd = bit3 */
#endif
    /* Sharp left curve (L only = 1): left wheel brakes to 0, right speeds up with NO bridge reverse. */
    dev.mcp_b = (uint8_t)((dev.mcp_b & ~7u) | line_raw_for(1u));
    tick(120);
    assert(app.mode == MODE_LINE && app.left == 0 && app.right > app.line_pwm);
#if MOTOR_SWAP_LR && MOTOR_LEFT_INVERT && !MOTOR_RIGHT_INVERT
    assert(last_mcp_dir == 0x09 && pwm_l > 0 && pwm_r == 0);
#endif
    /* Curve overshoot to all-white (000): does NOT stop! Pivots left (-spin, +spin) for >1.2s,
       then sweeps opposite (+spin, -spin) past 1.6s. */
    dev.mcp_b = (uint8_t)((dev.mcp_b & ~7u) | line_raw_for(0u));
    tick(1200);
    assert(app.mode == MODE_LINE && app.moving && app.line_searching);
    assert(!strcmp(oled_rows[0], ZH_LINE_UI_SEARCH) && app.left < 0 && app.right > 0);
#if MOTOR_SWAP_LR && MOTOR_LEFT_INVERT && !MOTOR_RIGHT_INVERT
    assert(last_mcp_dir == 0x05); /* Ch A (right) fwd = bit0, Ch B (left) rev = bit2 */
#endif
    tick(600); /* Now ~1800ms lost -> reverse sweep right (+spin, -spin). */
    assert(app.mode == MODE_LINE && app.moving && app.line_searching && app.left > 0 && app.right < 0);
    /* Re-acquire line (all-black intersection 111): exits searching cleanly without stopping. */
    dev.mcp_b = (uint8_t)((dev.mcp_b & ~7u) | line_raw_for(7u));
    tick(120);
    assert(app.mode == MODE_LINE && app.moving && !app.line_searching && app.left > 0 && app.right > 0);
    /* Straight run >=400ms then all-white -> brief forward bridge then oscillating sweep,
       finally stops safely after 6000ms continuous off-track. */
    dev.mcp_b = (uint8_t)((dev.mcp_b & ~7u) | line_raw_for(2u));
    tick(500);
    dev.mcp_b = (uint8_t)((dev.mcp_b & ~7u) | line_raw_for(0u));
    tick(50);
    assert(app.mode == MODE_LINE && app.line_searching && app.left > 0 && app.right > 0);
    tick(250); /* Past 120ms gap -> oscillating pivot starts. */
    assert(app.mode == MODE_LINE && app.line_searching && app.left * app.right < 0);
    tick(6000);
    assert(app.mode != MODE_LINE && !app.moving && (app.faults & F_LINE));
    assert(!strcmp(oled_rows[0], ZH_LINE_UI_IDLE) && strstr(oled_rows[2], ZH_LINE_ST_LOST));
    /* Restart directly from lost standby with 1 knob press, then E-stop halts immediately. */
    dev.mcp_b = (uint8_t)((dev.mcp_b & ~7u) | line_raw_for(2u));
    knob_press(); tick(120);
    assert(app.mode == MODE_LINE && app.moving);
    pb |= BIT(13); irq_faults |= F_ESTOP; tick(20);
    assert(!app.moving && !pwm_l && !pwm_r && !strcmp(oled_rows[0], ZH_FS_ESTOP));
    tick(1050);
    assert(!strcmp(oled_rows[0], ZH_LINE_UI_IDLE) && strstr(oled_rows[2], ZH_LINE_ST_ESTOP));
    /* Cannot restart while E-stop held. */
    knob_press();
    assert(app.mode != MODE_LINE && !app.moving);
    /* Release E-stop -> restarts with 1 press, then knob press pauses cleanly. */
    pb &= ~BIT(13); tick(40);
    dev.mcp_b = (uint8_t)((dev.mcp_b & ~7u) | line_raw_for(2u));
    knob_press(); tick(220);
    assert(app.mode == MODE_LINE && app.moving);
    knob_press(); tick(40);
    assert(!app.moving && !strcmp(oled_rows[0], ZH_LINE_UI_IDLE) && strstr(oled_rows[2], ZH_LINE_ST_READY));
    /* Red button exits manual line UI back to Home. */
    dev.mcp_b ^= BIT(6); tick(40); dev.mcp_b ^= BIT(6); tick(40);
    assert(!strcmp(oled_rows[0], ZH_HOME_HDR_ARM));
    pb |= BIT(8);
    knob(-1);
    assert(strstr(oled_rows[0], "25/26") && strstr(oled_rows[1], ZH_MENU_24));
    knob_press();
    assert(dev.light && dev.light_mode == LIGHT_MANUAL_ON && !strcmp(oled_rows[0], ZH_FS_LIGHT));
    tick(1050);
    knob_press();
    assert(!dev.light && dev.light_mode == LIGHT_AUTO && !strcmp(oled_rows[0], ZH_NOTICE_OK_HDR));
    assert(!strcmp(oled_rows[1], ZH_MSG_LIGHT_OFF_AUTO));
    knob(-1);
    assert(strstr(oled_rows[0], "24/26") && strstr(oled_rows[1], ZH_MENU_23));
    knob_press();
    assert(app.lid == LID_OPENING && app.manual_open && !strcmp(oled_rows[0], ZH_FS_OPEN));
    pb |= BIT(14); tick(1250);
    assert(app.lid == LID_WAIT && app.manual_open);
    knob_press();
    assert(app.lid == LID_CLOSING && !app.manual_open && !strcmp(oled_rows[0], ZH_FS_CLOSE));
    pb &= ~BIT(14); tick(1400);
    assert(app.lid == LID_IDLE);
    /* 12. Servo test screen. */
    command(0, "SERVO 1420"); tick(20);
    assert(app.lid == LID_HELD && !strcmp(oled_rows[0], ZH_ACT_SERVO_HDR));
    assert(strstr(oled_rows[1], "1420us"));
    puts("PASS activity OLED: J21 auto open/close, manual open/retrieve, manual light toggle, "
         "1s fullscreen popups returning to home, beam block, reject reasons, manual/line and servo");
    return 0;
}
static int operation_audio_test(void) {
#if BUZZER_USE_SPEAKER
    uint32_t seq = last_seq;
    unsigned writes = nor_writes;
    command(0, "BEEP"); command(0, "BEEP 0"); command(0, "BEEP 3");
    command(0, "BEEP 2 1"); command(0, "BEEP 1x");
    settings.mute = 1; command(0, "BEEP 1"); settings.mute = 0;
    uint8_t old_volume = settings.volume;
    settings.volume = 0; command(0, "BEEP 2"); settings.volume = old_volume;
    assert(!strcmp(response, "ERR BEEP MUTED\r\n"));
    app.armed = true; command(0, "BEEP 2"); app.armed = false;
    app.moving = true; command(0, "BEEP 1"); app.moving = false;
    app.lid = LID_OPENING; command(0, "BEEP 2"); app.lid = LID_IDLE;
    assert(!strcmp(response, "ERR BEEP DISARM AND IDLE\r\n"));
    speaker_busy = true; command(0, "BEEP 1"); speaker_busy = false;
    assert(!strcmp(response, "ERR AUDIO BUSY\r\n") && !speaker_tests);
    command(0, "BEEP 1"); assert(speaker_tests == 1 && test_tones == 1);
    command(1, "BEEP 2"); assert(speaker_tests == 2 && test_tones == 2);
    assert(!strcmp(response, "OK BEEP QUEUED\r\n") && seq == last_seq && writes == nor_writes);
    assert(!app.armed && !pwm_l && !pwm_r && !servo && app.lid == LID_IDLE);
    puts("PASS speaker test commands: PC+BT, idle/disarmed, audible, no writes or motion");
#endif
    unsigned faults = fault_prompts, full = full_prompts, low = low_prompts;
    pb |= BIT(13); irq_faults |= F_ESTOP; tick(50); /* Model the platform EXTI handler. */
    assert(app.faults & F_ESTOP);
    assert(!app.armed && !pwm_l && !pwm_r);
    tick(6500);
    dev.full = true; dev.vbat_mv = 6500; tick(4000);
    assert(fault_prompts == faults && full_prompts == full && low_prompts == low);
    command(0, "MODE QUERY"); app_card(&users[1].uid); tick(50);
    assert(full_prompts == full); /* Querying a card is not a deposit attempt. */
    command(0, "MODE DEPOSIT"); app_card(&users[1].uid); tick(50);
    assert(full_prompts == full + 1);
    dev.full = false; app_card(&users[1].uid); tick(50);
    assert(low_prompts == low + 1);
    dev.vbat_mv = 7400; app_card(&users[1].uid); tick(50);
    assert(fault_prompts == faults + 1 && !pwm_l && !pwm_r && !servo);
    app_back(); tick(6500);
    assert(fault_prompts == faults + 1 && full_prompts == full + 1 && low_prompts == low + 1);
    puts("PASS operation audio: idle fault/full/battery remain silent; deposit attempts report "
         "full/low/fault once; query/BACK do not speak alarms and stopping interlocks remain active");
    return 0;
}
static void knob(int direction) {
    const unsigned forward[4] = {1, 0, 2, 3}, backward[4] = {2, 0, 1, 3};
    const unsigned *states = direction > 0 ? forward : backward;
    for (unsigned i = 0; i < 4; i++) {
        pb = (uint16_t)((pb & ~(BIT(3) | BIT(4))) | (states[i] << 3));
        tick(4);
    }
    tick(210);
}
static void knob_press(void) {
    dev.mcp_b &= ~BIT(4); tick(60);
    dev.mcp_b |= BIT(4); tick(250);
}
static int volume_test(void) {
    tick(3500);
    pb |= BIT(3) | BIT(4); tick(30);
    for (unsigned i = 0; i < 22; i++) {
        dev.mcp_b |= BIT(5); tick(50);
        dev.mcp_b &= ~BIT(5); tick(250);
    }
    assert(strstr(oled_rows[1], ZH_MENU_22));
    knob_press();
    assert(!strcmp(oled_rows[0], ZH_VOL_HDR));
    assert(strstr(oled_rows[1], "100 / 100"));
    assert(!strcmp(oled_rows[2], ZH_VOL_SAVE_HINT) && !strcmp(oled_rows[3], ZH_VOL_CANCEL_HINT));
    uint32_t seq = last_seq;
    unsigned writes = nor_writes;
    for (unsigned i = 0; i < 110; i++) knob(-1);
    assert(volume_preview_level == 0 && settings.volume == 100 && last_seq == seq);
    assert(nor_writes == writes); /* Turning never wears NOR. */
    for (unsigned i = 0; i < 110; i++) knob(1);
    assert(volume_preview_level == 100);
    for (unsigned i = 0; i < 40; i++) knob(-1);
    assert(volume_preview_level == 60 && settings.volume == 100);
    unsigned beeps_before_vol = beep_calls;
    knob_press(); tick(300);
    assert(settings.volume == 60 && last_seq == seq + 1 && volume_prompts == 1);
#if BUZZER_USE_SPEAKER
    assert(beep_calls == beeps_before_vol); /* Track 7 confirms volume save; no trailing beep. */
#else
    assert(beep_calls == beeps_before_vol + 1 && last_beep_count == 2);
#endif
    assert(!strcmp(oled_rows[0], ZH_NOTICE_OK_HDR) && strstr(oled_rows[1], "60/100"));
    assert(users[0].role == ROLE_ADMIN && users[1].role == ROLE_USER);
    assert(settings.calibrated && settings.close_us == 1400 && settings.open_us == 1700);
    tick(6500); app_confirm(); tick(250);
    writes = nor_writes; seq = last_seq;
    knob_press(); tick(250);
    assert(volume_prompts == 2 && last_seq == seq && nor_writes == writes);
    tick(6500); app_confirm(); tick(250); /* Same VOLUME menu: re-enter. */
    knob(-1);
    seq = last_seq;
    dev.mcp_b |= BIT(6); tick(50);
    dev.mcp_b &= ~BIT(6); tick(250);
    assert(settings.volume == 60 && volume_preview_level == -1 && last_seq == seq);
    tick(6500); app_confirm(); tick(250); knob(-1); tick(31000);
    assert(settings.volume == 60 && volume_preview_level == -1 && last_seq == seq);
    app_confirm(); tick(250);
    for (unsigned i = 0; i < 65; i++) knob(-1);
    knob_press(); tick(300);
    assert(settings.volume == 0 && volume_prompts == 2); /* Zero saves silently. */
    storage_init();
    while (store_state == STORE_LOADING) storage_step(true);
    assert(store_state == STORE_READY && settings.volume == 0);
    assert(users[0].role == ROLE_ADMIN && users[1].role == ROLE_USER);
    puts("PASS volume UI: physical encoder 0..100 limits, preview/no writes, save without admin, "
         "saved-level prompt, red cancel, timeout restore, silent zero and reboot persistence");
    return 0;
}
int main(int argc, char **argv) {
    if (argc == 2 && !strcmp(argv[1], "buttons"))
        return buttons_test();
    memset(flash, 255, sizeof(flash));
    dev.nor = true;
    storage_init();
    while (store_state == STORE_LOADING)
        storage_step(true);
    assert(storage_format());
    while (store_state == STORE_BUSY)
        storage_step(true);
    Transaction t = {0};
    t.type = TX_REGISTER;
    t.id = 1;
    t.uid.len = 4;
    t.uid.b[0] = 1;
    t.role = ROLE_ADMIN;
    t.status = USER_ACTIVE;
    commit(&t);
    t.id = 2;
    t.uid.b[0] = 2;
    t.role = ROLE_USER;
    commit(&t);
    t = (Transaction){0};
    t.type = TX_CONFIG;
    settings_defaults(&t.settings);
    t.settings.close_us = 1400;
    t.settings.open_us = 1700;
    t.settings.calibrated = 1;
    commit(&t);
    dev.mcp = dev.mpu = dev.adc_valid = dev.range_valid = dev.rfid = true;
    dev.mcp_b = idle_buttons();
    dev.vbat_mv = 7400;
    dev.range_mm = 150;
    dev.oled = true;
    app_init();
    tick(700);
    if (argc == 2 && !strcmp(argv[1], "ui"))
        return ui_test();
    if (argc == 2 && !strcmp(argv[1], "activity"))
        return activity_test();
    if (argc == 2 && !strcmp(argv[1], "volume"))
        return volume_test();
    if (argc == 2 && !strcmp(argv[1], "audio"))
        return operation_audio_test();
    assert(!app.armed && !pwm_l && !pwm_r && !servo);
    uint32_t before_role = last_seq;
    command(0, "ROLE 2 ADMIN"); command(0, "CONFIRM"); tick(50);
    assert(users[1].role == ROLE_USER && last_seq == before_role);
    command(1, "DELETE 2"); command(1, "CONFIRM"); tick(50);
    assert(users[1].status == USER_ACTIVE && last_seq == before_role);
    command(1, "CFG");
    assert(strstr(bt_log, "OK CFG ") && strstr(bt_log, "CLOSE=1400") && strstr(bt_log, "OPEN=1700") &&
           strstr(bt_log, "VOL=100"));
    command(1, "VOLUME 75"); tick(100);
    assert(settings.volume == 75 && last_seq == before_role + 1);
    bt_clear();
    command(1, "USERS"); tick(80);
    assert(strstr(bt_log, "USER,1,") && strstr(bt_log, "USER,2,") && strstr(bt_log, "END\r\n"));
    /* Bluetooth ARM CONFIRM obeys safety interlocks, then succeeds when clean. */
    dev.vbat_mv = 6500;
    command(1, "ARM CONFIRM");
    assert(!app.armed);
    dev.vbat_mv = 7400;
    command(1, "ARM CONFIRM");
    assert(app.armed);
    command(0, "MODE MANUAL");
    command(1, "MOVE F 25");
    tick(180);
    assert(pwm_l > 0 && pwm_r > 0);
    tick(130);
    assert(!pwm_l && !pwm_r && (app.faults & F_COMMAND));
    tick(500);
    assert(!pwm_l);
    command(0, "CLEAR");
    assert(app.faults == 0);
    command(1, "MOVE F 25junk");
    tick(150);
    assert(!pwm_l && !pwm_r);
    command(1, "MOVE F 25");
    tick(180);
    assert(pwm_l);
    command(1, "STOP");
    assert(!pwm_l && !pwm_r);
    command(0, "CLEAR");
    tick(100);
    assert(!pwm_l);
    pb |= BIT(13);
    command(1, "MOVE F 25");
    tick(20);
    assert(!pwm_l);
    pb &= ~BIT(13);
    command(0, "CLEAR");
    command(1, "MOVE F 25");
    tick(180);
    refresh = false;
    tick(60);
    assert(!pwm_l && (app.faults & F_MCP));
    refresh = true;
    tick(120);
    command(0, "CLEAR");
    assert(!app.faults);
    mcp_fail = true;
    command(1, "MOVE F 25");
    tick(20);
    assert(!pwm_l && (app.faults & F_MCP));
    mcp_fail = false;
    dev.mcp = true;
    tick(120);
    command(0, "CLEAR");
    command(0, "MODE DEPOSIT");
    tick(600);
    Uid uid = users[1].uid;
    unsigned beeps_card = beep_calls;
    app_card(&uid);
    assert(app.deposit_armed && app.lid == LID_IDLE && beep_calls == beeps_card + 1 &&
           last_beep_count == 1);
    dev.mcp_b &= ~BIT(3);
    tick(350);
    dev.mcp_b |= BIT(3);
    assert(app.lid == LID_OPENING);
    pb |= BIT(14);
    tick(1450);
    assert(app.lid == LID_WAIT);
    pa &= ~BIT(12);
    tick(50);
    pa |= BIT(12);
    tick(150);
    assert(users[1].points == 1 && users[1].count == 1 && beep_calls == beeps_card + 2 &&
           last_beep_count == 2);
    for (unsigned i = 0; i < 3; i++) {
        pa &= ~BIT(12);
        tick(50);
        pa |= BIT(12);
        tick(120);
    }
    assert(users[1].points == 1);
    tick(2200);
    pb &= ~BIT(14);
    tick(1400);
    assert(app.lid == LID_IDLE);
    app_card(&uid);
    assert(app.deposit_armed && app.lid == LID_IDLE);
    dev.mcp_b &= ~BIT(3);
    tick(350);
    dev.mcp_b |= BIT(3);
    assert(app.lid == LID_OPENING);
    pb |= BIT(14);
    tick(1450);
    pa &= ~BIT(12);
    tick(2200);
    assert(app.lid == LID_HELD && users[1].points == 1);
    pa |= BIT(12);
    tick(200);
    command(0, "CLEAR");
    command(0, "CLOSE");
    assert(app.lid == LID_CLOSING);
    pb &= ~BIT(14);
    tick(1400);
    assert(app.lid == LID_IDLE);
    command(1, "MODE QUERY");
    bt_clear();
    app_card(&users[0].uid);
    assert(app_admin() && strstr(bt_log, "CARD 01000000") && strstr(bt_log, "ADMIN AUTH 60 SECONDS"));
    uint32_t seq = last_seq;
    /* Full admin account management works over Bluetooth when admin card is authenticated. */
    command(1, "DELETE 2");
    command(1, "CONFIRM");
    command(1, "CONFIRM");
    tick(100);
    assert(users[1].status == USER_DELETED && last_seq == seq + 1);
    unsigned beeps_tx = beep_calls;
    command(1, "RESTORE 2"); command(1, "CONFIRM"); tick(100);
    assert(users[1].status == USER_ACTIVE && beep_calls == beeps_tx + 1 && last_beep_count == 2);
    uint32_t balance = users[1].points, count = users[1].count;
    seq = last_seq;
    command(1, "ROLE 2 INVALID"); tick(50);
    assert(users[1].role == ROLE_USER && last_seq == seq);
    command(1, "ROLE 2 ADMIN"); tick(250);
    assert(users[1].role == ROLE_USER && strstr(oled_rows[0], "30"));
    assert(strstr(oled_rows[1], "2:") && strstr(oled_rows[1], ZH_ROLE_ADMIN));
    assert(!strcmp(oled_rows[2], ZH_HINT_BLUE_HOLD) && !strcmp(oled_rows[3], ZH_HINT_RED_CANCEL));
    command(1, "CONFIRM"); tick(100);
    assert(users[1].role == ROLE_ADMIN && users[1].points == balance && users[1].count == count);
    command(1, "ROLE 1 USER"); command(1, "CONFIRM"); tick(100);
    assert(users[0].role == ROLE_USER && !app_admin());
    app_card(&users[1].uid);
    assert(app_admin());
    seq = last_seq;
    command(1, "ROLE 2 USER"); command(1, "CONFIRM"); tick(100);
    assert(users[1].role == ROLE_ADMIN && last_seq == seq);
    /* Bluetooth manual open/close and full CSV export work cleanly. */
    command(1, "OPEN"); tick(20);
    assert(app.lid == LID_OPENING && app.manual_open);
    pb |= BIT(14); tick(1250);
    command(1, "CLOSE"); tick(20);
    assert(app.lid == LID_CLOSING);
    pb &= ~BIT(14); tick(1400);
    assert(app.lid == LID_IDLE);
    /* Runtime sensor toggle over Bluetooth (SOFF in CFG, E-stop stays enforced). */
    bt_clear();
    command(1, "SENSOR 4 0"); /* Disable NEAR IR */
    command(1, "SENSOR 1 0"); /* Disable F3 BEAM */
    command(1, "SENSOR 5 0"); /* Disable COLLISION */
    command(1, "SENSOR 7 0"); /* Disable MPU tilt */
    command(1, "SENSOR 9 0"); /* Disable LINE tracker */
    command(1, "CFG");
    assert(strstr(bt_log, "SOFF="));
    assert((dev.sensor_off & (S_NEAR | S_BEAM | S_COLL | S_MPU | S_LINE)) ==
           (S_NEAR | S_BEAM | S_COLL | S_MPU | S_LINE));
    command(1, "MODE CONVENIENCE"); tick(50);
    dev.mcp_b &= ~BIT(3); tick(400);
    assert(app.lid == LID_IDLE); /* NEAR disabled -> no auto open */
    dev.mcp_b |= BIT(3);
    pa &= ~BIT(12); tick(30);
    assert(!app.beam_active); /* BEAM disabled -> ignored */
    pa |= BIT(12); tick(20);
    pb |= BIT(12); dev.roll10 = 300; tick(250);
    assert(!(app.faults & (F_COLLISION | F_TILT))); /* COLL & MPU disabled */
    assert(!app_line_sensors());
    command(1, "LINE START 1");
    assert(app.mode != MODE_LINE); /* LINE disabled */
    pb &= ~BIT(12); dev.roll10 = 0;
    command(1, "SENSOR 4 1"); command(1, "SENSOR 1 1"); command(1, "SENSOR 5 1");
    command(1, "SENSOR 7 1"); command(1, "SENSOR 9 1");
    command(1, "SENSOR 10 0"); /* Out of range rejected */
    assert((dev.sensor_off & (S_NEAR | S_BEAM | S_COLL | S_MPU | S_LINE)) == 0);
    bt_clear();
    command(1, "EXPORT"); tick(1200);
    assert(strstr(bt_log, "USER,1,") && strstr(bt_log, "LOG,") && strstr(bt_log, "END\r\n"));
    printf("PASS app: boot-disarmed, full PC+BT protocol, auth guards, malformed commands, 300ms timeout, STOP "
           "latch, estop interlock, stale MCP, direction failure, one-credit session, obstruction "
           "hold/close, confirmed admin transaction, role authorization/confirmation/last-admin guard\n");
    return 0;
}
