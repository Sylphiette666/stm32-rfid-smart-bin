#include "app.h"
#include "devices.h"
#include "storage.h"
#include "platform.h"
#include "zh_strings.h"
#include <string.h>
#include <stdio.h>
#include <stdlib.h>
#include <errno.h>
bool local_setup;
static bool admin_active, register_wait, register_admin, pending_valid, confirm_wait, exporting,
    export_users_only;
static uint32_t admin_at, setup_at, pending_at, export_at, export_seq, ui_at, button_at, combo_at;
static uint8_t menu, view, export_port, record_page;
static uint16_t export_index, record_scan;
static uint8_t recent[10][64];
static unsigned recent_n;
static Transaction pending;
static Uid last_card;
static uint16_t admin_id;
/* Eight UTF-8 rows rendered by display_panel (16x16 CJK + 8x16 ASCII). */
static char screen[8][OLED_ROW_BYTES], notice[127];
static uint32_t notice_at, activity_at, splash_at;
static bool card_view, menu_open, splash_seen;
static bool volume_edit, volume_saving, line_ui;
static uint8_t volume_draft, prev_line_bits;
enum {
    BANNER_NONE,
    BANNER_NEAR,
    BANNER_FAULT
};
enum { FS_NONE, FS_OPEN, FS_CLOSE, FS_TRASH, FS_LIGHT, FS_ESTOP };
static uint8_t banner_kind, fs_kind, prev_lid, prev_mode;
static int16_t prev_left, prev_right;
static uint32_t banner_at, banner_ms, banner_faults, fs_at, prev_beam_pulse_at, prev_faults;
static bool prev_moving, prev_beam_active, prev_light, prev_estop_raw, ui_dirty, ui_seeded,
    banner_near_rej;
static void trigger_fs(uint8_t kind, uint32_t now) {
    fs_kind = kind;
    fs_at = now;
    ui_dirty = true;
}
static void volume_cancel(void) {
    volume_edit = false;
    audio_volume_preview(-1);
}
static void volume_feedback(void) {
    char msg[32];
    snprintf(msg, sizeof(msg), "VOLUME %u/100 SAVED", settings.volume);
    app_message(msg);
    if (settings.volume)
        audio_queue(7, true);
}
void app_ui_init(void) {
    volume_cancel();
    line_ui = false;
    prev_line_bits = 0xff;
    memset(screen, 0, sizeof(screen));
    notice[0] = 0;
    card_view = menu_open = splash_seen = false;
    notice_at = activity_at = millis();
    banner_kind = BANNER_NONE;
    fs_kind = FS_NONE;
    banner_at = banner_ms = banner_faults = fs_at = 0;
    prev_lid = app.lid;
    prev_mode = app.mode;
    prev_left = app.left;
    prev_right = app.right;
    prev_moving = app.moving;
    prev_beam_active = app.beam_active;
    prev_beam_pulse_at = app.beam_pulse_at;
    prev_light = dev.light;
    prev_estop_raw = (gpio_b() & BIT(13)) != 0;
    prev_faults = app.faults | irq_faults;
    ui_dirty = ui_seeded = banner_near_rej = false;
}
void app_notice(const char *s) {
    if (!strncmp(s, BOOT_PREFIX, sizeof(BOOT_PREFIX) - 1))
        return; /* The startup screen has its own timer, beginning when OLED is ready. */
    if (!strcmp(s, "DEPOSIT +1 COMMITTED")) {
        notice[0] = 0;
        trigger_fs(FS_TRASH, millis());
        return;
    }
    if (!strcmp(s, "NO DEPOSIT")) {
        notice[0] = 0;
        ui_dirty = true;
        return;
    }
    volume_cancel();
    snprintf(notice, sizeof(notice), "%s", s);
    notice_at = millis();
    menu_open = false;
    banner_kind = BANNER_NONE;
    ui_dirty = true;
}
static void menu_touch(void) {
    activity_at = millis();
    card_view = false;
    menu_open = true;
    notice[0] = 0;
    banner_kind = BANNER_NONE;
    if (fs_kind != FS_ESTOP)
        fs_kind = FS_NONE;
    ui_dirty = true;
}
extern bool app_line_start(unsigned target);
extern bool app_close(void);
extern bool app_servo_test(unsigned pulse);
static const char *const modes[] = {"DEPOSIT", "QUERY",       "MANUAL",
                                    "LINE",    "CONVENIENCE", "MAINTENANCE"};
static const char *const modes_zh[6] = {ZH_MODE_DEPOSIT,     ZH_MODE_QUERY,
                                        ZH_MODE_MANUAL,      ZH_MODE_LINE,
                                        ZH_MODE_CONVENIENCE, ZH_MODE_MAINTENANCE};
static const char *const menus_zh[26] = {
    ZH_MENU_0,  ZH_MENU_1,  ZH_MENU_2,  ZH_MENU_3,  ZH_MENU_4,  ZH_MENU_5,  ZH_MENU_6,
    ZH_MENU_7,  ZH_MENU_8,  ZH_MENU_9,  ZH_MENU_10, ZH_MENU_11, ZH_MENU_12, ZH_MENU_13,
    ZH_MENU_14, ZH_MENU_15, ZH_MENU_16, ZH_MENU_17, ZH_MENU_18, ZH_MENU_19, ZH_MENU_20,
    ZH_MENU_21, ZH_MENU_22, ZH_MENU_23, ZH_MENU_24, ZH_MENU_25};
static bool uid_equal(const Uid *a, const Uid *b) {
    return a->len == b->len && !memcmp(a->b, b->b, a->len);
}
bool app_admin(void) {
    User *u = user_id(admin_id);
    return admin_active && u && u->status == USER_ACTIVE && u->role == ROLE_ADMIN &&
           !elapsed(millis(), admin_at, 60000);
}
void app_admin_touch(void) { admin_at = millis(); }
static bool setup_valid(void) { return local_setup && !elapsed(millis(), setup_at, 60000); }
void serial_notify(const char *s) {
    if (!(exporting && export_port == 0))
        serial_send(0, s);
    if (!(exporting && export_port == 1))
        serial_send(1, s);
}
static void reply(unsigned port, const char *s) {
    serial_send((uint8_t)port, s);
    serial_send((uint8_t)port, "\r\n");
    if (strcmp(s, "OK"))
        app_notice(s);
}
static void show_user(const User *u) {
    char b[100];
    if (!u) {
        app_message("UNKNOWN CARD");
        return;
    }
    snprintf(b, sizeof(b), "USER %u POINTS %lu COUNT %lu STATE %u", u->id, (unsigned long)u->points,
             (unsigned long)u->count, u->status);
    serial_notify(b);
    serial_notify("\r\n");
    app.selected = u->id;
}
void app_card(const Uid *uid) {
    volume_cancel();
    last_card = *uid;
    card_view = true;
    menu_open = false;
    banner_kind = BANNER_NONE;
    if (fs_kind != FS_ESTOP)
        fs_kind = FS_NONE;
    activity_at = millis();
    notice[0] = 0;
    ui_dirty = true;
    char s[48];
    unsigned n = 0;
    for (unsigned i = 0; i < uid->len; i++)
        n += (unsigned)snprintf(s + n, sizeof(s) - n, "%02X", uid->b[i]);
    serial_notify("CARD ");
    serial_notify(s);
    serial_notify("\r\n");
    beep(1);
    if (app.moving || app.lid != LID_IDLE) {
        app_message("BUSY CARD IGNORED");
        return;
    }
    app_cancel_deposit_arm();
    User *u = user_uid(uid);
    if (register_wait) {
        if ((register_admin && !setup_valid()) || (!register_admin && !app_admin())) {
            register_wait = false;
            app_message("ERR AUTH EXPIRED");
            return;
        }
        if (u && !register_admin) {
            show_user(u);
            app_message("ALREADY_REGISTERED");
            return;
        }
        memset(&pending, 0, sizeof(pending));
        pending.type = u ? TX_ADMIN_RECOVER : TX_REGISTER;
        pending.id = u ? u->id : storage_next_id();
        pending.uid = *uid;
        pending.role = register_admin ? ROLE_ADMIN : ROLE_USER;
        pending.status = USER_ACTIVE;
        pending_valid = confirm_wait = true;
        pending_at = millis();
        register_wait = false;
        app_message("CONFIRM REGISTER / BACK");
        return;
    }
    if (confirm_wait) {
        pending_valid = confirm_wait = false;
        app_message("PENDING CANCELLED BY CARD");
        return;
    }
    show_user(u);
    if (!u || u->status != USER_ACTIVE)
        return;
    if (u->role == ROLE_ADMIN) {
        admin_active = true;
        admin_id = u->id;
        admin_at = millis();
        app_message("ADMIN AUTH 60 SECONDS");
        return;
    }
    if (app.mode == MODE_DEPOSIT) {
        if (app_arm_deposit(u->id)) {
            app_message("DEPOSIT READY: WAVE NEAR");
        } else {
            app_message("ERR DEPOSIT INTERLOCK");
            audio_queue(dev.full ? 4 : dev.adc_valid && dev.vbat_mv <= 7000 ? 6 : 5, true);
        }
    }
}
static bool start_pending(Transaction *t) {
    if (app.moving || app.left || app.right ||
        (app.lid != LID_IDLE && !(app.lid == LID_HELD && t->type == TX_CONFIG)) ||
        store_state != STORE_READY || exporting || pending_valid)
        return false;
    if (t->type == TX_CONFIG)
        servo_output(0);
    pending = *t;
    pending_valid = confirm_wait = true;
    pending_at = millis();
    app_message("CONFIRM / BACK CANCEL");
    return true;
}
static bool change_mode(unsigned mode) {
    if (mode > MODE_MAINTENANCE || app.moving || app.left || app.right || app.lid != LID_IDLE ||
        exporting)
        return false;
    if (mode == MODE_MAINTENANCE && !app_admin())
        return false;
    app.mode = (uint8_t)mode;
    app_cancel_deposit_arm();
    app_stop(0);
    view = 0;
    char s[32];
    snprintf(s, sizeof(s), "MODE %s", modes[mode]);
    app_notice(s);
    return true;
}
static void prepare_redeem(int cost) {
    User *u = user_id(app.selected);
    if (!u || u->status != USER_ACTIVE || !uid_equal(&u->uid, &last_card)) {
        app_message("SCAN USER CARD IN QUERY");
        return;
    }
    Transaction t = {0};
    t.type = TX_REDEEM;
    t.id = u->id;
    t.delta = -cost;
    if (u->points < (unsigned)cost || !start_pending(&t))
        app_message("ERR BALANCE OR BUSY");
}
void app_confirm(void) {
    menu_touch();
    if (line_ui) {
        if (app.mode == MODE_LINE && app.line_free) {
            app_line_manual_stop();
            beep(1);
        } else if (app_line_manual_start()) {
            beep(1);
        } else {
            beep(2);
        }
        ui_dirty = true;
        return;
    }
    if (volume_edit) {
        Transaction t = {0};
        t.type = TX_CONFIG;
        t.settings = settings;
        t.settings.volume = volume_draft;
        if (app.moving || app.lid != LID_IDLE || exporting || pending_valid ||
            store_state != STORE_READY) {
            app_message("ERR VOLUME BUSY");
        } else if (volume_draft == settings.volume) {
            volume_cancel();
            volume_feedback(); /* Feedback without another NOR write. */
        } else if (storage_begin(&t)) {
            /* Physical UI may change volume only; generic SET privileges stay intact. */
            pending = t;
            pending_valid = volume_saving = true;
            confirm_wait = false;
            volume_cancel();
            app_message("SAVING VOLUME");
        } else {
            app_message("ERR VOLUME SAVE");
        }
        return;
    }
    if (confirm_wait && pending_valid) {
        bool authorized = false;
        if (pending.type == TX_REGISTER)
            authorized = pending.role == ROLE_ADMIN ? setup_valid() : app_admin();
        else if (pending.type == TX_ADMIN_RECOVER)
            authorized = setup_valid();
        else if (pending.type == TX_STATUS || pending.type == TX_ROLE)
            authorized = app_admin();
        else if (pending.type == TX_CONFIG)
            authorized = app_admin() || setup_valid();
        else if (pending.type == TX_REDEEM) {
            User *u = user_id(pending.id);
            authorized = u && uid_equal(&u->uid, &last_card);
        }
        if (elapsed(millis(), pending_at, 30000) || !authorized || exporting || app.moving ||
            (app.lid != LID_IDLE && !(app.lid == LID_HELD && pending.type == TX_CONFIG))) {
            pending_valid = confirm_wait = false;
            app_message("ERR CONFIRM EXPIRED/BUSY");
            return;
        }
        if (storage_begin(&pending)) {
            confirm_wait = false;
            app_message("COMMITTING");
        } else {
            pending_valid = confirm_wait = false;
            app_message("ERR TRANSACTION REJECTED");
        }
        return;
    }
    Transaction t = {0};
    switch (menu) {
    case 0:
    case 1:
    case 2:
        if (!change_mode(menu))
            app_message("ERR MODE BUSY");
        break;
    case 3:
    case 4:
        if (!app_line_start(menu - 2))
            app_message("ERR LINE INTERLOCK");
        break;
    case 5:
        if (!change_mode(MODE_CONVENIENCE))
            app_message("ERR MODE BUSY");
        break;
    case 6:
        app_stop(0);
        view = 1;
        recent_n = 0;
        record_scan = 0;
        record_page = 0;
        break;
    case 7:
        app_stop(0);
        view = 2;
        break;
    case 8:
        if (app_admin()) {
            register_wait = true;
            register_admin = false;
            app_admin_touch();
            app_message("SCAN NEW USER CARD");
        } else
            app_message("ERR ADMIN REQUIRED");
        break;
    case 9:
    case 10:
        if (app_admin()) {
            t.type = TX_STATUS;
            t.id = app.selected;
            t.status = menu == 9 ? USER_LOST : USER_DELETED;
            start_pending(&t);
        } else
            app_message("ERR ADMIN REQUIRED");
        break;
    case 11:
    case 12:
        prepare_redeem(menu == 11 ? 5 : 10);
        break;
    case 13:
        if (!change_mode(MODE_MAINTENANCE) || !app_open(0, true))
            app_message("ERR ADMIN/BUSY");
        break;
    case 14:
    case 15:
        if (app_admin()) {
            uint8_t d[16] = {'S', 'B', 'I', 'N'};
            for (unsigned i = 0; i < 4; i++)
                d[4 + i] = (uint8_t)(last_seq >> (8 * i));
            uint32_t c = crc32(d, 12);
            for (unsigned i = 0; i < 4; i++)
                d[12 + i] = (uint8_t)(c >> (8 * i));
            if (!rfid_card_test(menu == 15, d))
                app_message("ERR CARD BUSY");
        } else
            app_message("ERR ADMIN REQUIRED");
        break;
    case 16:
        if (!app_clear())
            app_message("ERR SOURCE NOT RECOVERED");
        break;
    case 17:
        if (!app_close())
            app_message("ERR CLOSE INTERLOCK");
        break;
    case 18:
        if (app_admin()) {
            t.type = TX_CONFIG;
            t.settings = settings;
            t.settings.mute = !t.settings.mute;
            start_pending(&t);
        } else
            app_message("ERR ADMIN REQUIRED");
        break;
    case 19:
        if (!app_arm())
            app_message("ERR ARM INTERLOCK");
        else {
            menu_open = false;
            app_message("ARMED: bench calibration required");
        }
        break;
    case 20:
        app_stop(F_STOP);
        servo_output(0);
        app.armed = false;
        break;
    case 21:
        view = 3;
        break;
    case 22:
        if (app.moving || app.lid != LID_IDLE || exporting || pending_valid ||
            register_wait || store_state != STORE_READY) {
            app_message("ERR VOLUME BUSY");
        } else {
            volume_draft = settings.volume;
            volume_edit = true;
            view = 0;
            audio_volume_preview(volume_draft);
        }
        break;
    case 23:
        if (app.lid == LID_WAIT && app.manual_open) {
            if (!app_close())
                app_message("ERR CLOSE INTERLOCK");
        } else if (!app_manual_open()) {
            app_message("ERR OPEN INTERLOCK");
        }
        break;
    case 24:
        if (!devices_light_toggle()) {
            app_message("ERR LIGHT INTERLOCK");
        } else {
            menu_open = false;
            beep(1);
            if (dev.light) {
                serial_notify("LIGHT ON\r\n");
            } else {
                app_message(dev.light_mode == LIGHT_AUTO ? "LIGHT OFF AUTO" : "LIGHT OFF");
            }
        }
        break;
    case 25:
        if (app.lid != LID_IDLE || exporting || pending_valid || register_wait) {
            app_message("ERR MODE BUSY");
        } else {
            line_ui = true;
            menu_open = true;
            view = 0;
            notice[0] = 0;
            banner_kind = BANNER_NONE;
            beep(1);
            ui_dirty = true;
        }
        break;
    default:
        break;
    }
}
void app_back(void) {
    volume_cancel();
    line_ui = false;
    app_cancel_deposit_arm();
    card_view = menu_open = false;
    app_stop(F_STOP);
    if (app.lid != LID_IDLE && app.lid != LID_HELD) {
        servo_output(0);
        app.lid = LID_HELD;
        app.manual_open = false;
        app.hold_reason = HOLD_FAULT;
    }
    pending_valid = confirm_wait = register_wait = exporting = false;
    view = 0;
    app_message("STOP / PENDING CANCELLED");
}
void app_transaction_result(bool ok) {
    bool saved_volume = volume_saving;
    volume_saving = false;
    if (pending_valid) {
        if (ok && ((pending.type == TX_REGISTER && pending.role == ROLE_ADMIN) ||
                   pending.type == TX_ADMIN_RECOVER)) {
            local_setup = false;
            admin_active = true;
            admin_id = pending.id;
            admin_at = millis();
        }
        pending_valid = false;
    }
    if (ok && saved_volume) {
        volume_feedback();
    } else {
        app_message(ok ? "OK COMMITTED" : "ERR STORAGE");
    }
    if (ok && (!BUZZER_USE_SPEAKER || !saved_volume))
        beep(2);
}
static bool number(const char *s, long lo, long hi, long *v) {
    if (!s || !*s)
        return false;
    errno = 0;
    char *end;
    long n = strtol(s, &end, 10);
    if (errno || *end || n < lo || n > hi)
        return false;
    *v = n;
    return true;
}
static void status_line(unsigned port) {
    char b[220];
    snprintf(b, sizeof(b),
             "OK STATUS MODE=%s FAULT=%08lX ARM=%u LID=%u VBAT=%u SEQ=%lu STORE=%u MCP=%u MPU=%u "
             "RFID=%u NOR=%06lX OLED=%u FULL=%s RANGE=%u LOOP_MAX_MS=%lu\r\n",
             modes[app.mode], (unsigned long)(app.faults | irq_faults), app.armed, app.lid,
             dev.vbat_mv, (unsigned long)last_seq, store_state, dev.mcp, dev.mpu, dev.rfid,
             (unsigned long)dev.jedec, dev.oled,
             dev.full_unknown ? "UNKNOWN"
             : dev.full       ? "YES"
                              : "NO",
             dev.range_mm, (unsigned long)(app.max_loop_us / 1000));
    serial_send((uint8_t)port, b);
}
static void cfg_line(unsigned port) {
    uint32_t now = millis();
    unsigned admin_s =
        app_admin() ? (unsigned)((60000u - (now - admin_at) + 999u) / 1000u) : 0u;
    unsigned pend_s = (confirm_wait && pending_valid && !elapsed(now, pending_at, 30000))
                          ? (unsigned)((30000u - (now - pending_at) + 999u) / 1000u)
                          : 0u;
    char b[248];
    snprintf(b, sizeof(b),
             "OK CFG CLOSE=%u OPEN=%u FULL=%u CLEAR=%u PWM=%u LON=%u LOFF=%u ADC=%u ROLL0=%d "
             "PITCH0=%d CAL=%u MUTE=%u VOL=%u LMODE=%u LIGHT=%u ADMIN=%u PEND=%u PTYPE=%u REG=%u "
             "HOLD=%u DEPARM=%u SERVO=%u ST=%u/%u SEL=%u SOFF=%03X VER=%s\r\n",
             settings.close_us, settings.open_us, settings.full_mm, settings.clear_mm,
             settings.pwm_max, settings.light_on, settings.light_off, settings.adc_scale,
             settings.roll_zero, settings.pitch_zero, settings.calibrated, settings.mute,
             settings.volume, dev.light_mode, dev.light ? 1u : 0u, admin_s, pend_s,
             (confirm_wait && pending_valid) ? pending.type : 0u, register_wait ? 1u : 0u,
             app.hold_reason, app.deposit_armed ? app.deposit_armed_user : 0u, app.servo,
             app.stations, app.target, app.selected, (unsigned)dev.sensor_off, FW_VERSION);
    serial_send((uint8_t)port, b);
}
void app_command(uint8_t port, char *line) {
    char *v[6];
    unsigned n = 0;
    char *p = line;
    while (*p) {
        while (*p == ' ')
            p++;
        if (!*p)
            break;
        if (n == 6) {
            reply(port, "ERR TOO_MANY_ARGS");
            return;
        }
        v[n++] = p;
        while (*p && *p != ' ')
            p++;
        if (*p)
            *p++ = 0;
    }
    if (!n)
        return;
    long x;
    bool ok = false;
    if (!strcmp(v[0], "STOP")) {
        app_back();
        reply(port, "OK STOP");
        return;
    }
    if (!strcmp(v[0], "STATUS") && n == 1) {
        status_line(port);
        return;
    }
    if (!strcmp(v[0], "CFG") && n == 1) {
        cfg_line(port);
        return;
    }
    if (!strcmp(v[0], "RAW") && n == 1) {
        char s[220];
        snprintf(s, sizeof(s),
                 "RAW PA=%04X PB=%04X MCP_A=%02X MCP_B=%02X LIGHT=%u ROLL10=%d PITCH10=%d DHT=%u "
                 "TEMP10=%d RH10=%u AUDIO_FAIL=%u RF_VER=%02X\r\n",
                 gpio_a(), gpio_b(), dev.mcp_a, dev.mcp_b, dev.light_raw, dev.roll10, dev.pitch10,
                 dev.dht_valid, dev.temp10, dev.humidity10, dev.audio_failed, dev.rfid_version);
        serial_send(port, s);
        return;
    }
    if (!strcmp(v[0], "HELP") && n == 1) {
        reply(port, "STATUS CFG RAW STOP CLEAR MODE MOVE LINE QUERY USERS EXPORT CANCEL ARM "
                    "DISARM REGISTER LOST DELETE RESTORE REDEEM SELECT CONFIRM SET VOLUME SERVO "
                    "OPEN CLOSE LIGHT SENSOR CARD_READ CARD_WRITE ADMIN_RECOVER ROLE"
#if BUZZER_USE_SPEAKER
                    " BEEP"
#endif
        );
        return;
    }
#if BUZZER_USE_SPEAKER
    if (!strcmp(v[0], "BEEP")) {
        /* No app_notice here: even a rejected test must leave an open editor alone. */
        const char *result;
        if (n != 2 || !number(v[1], 1, 2, &x))
            result = "ERR BEEP 1 OR 2\r\n";
        else if (app.armed || app.moving || app.left || app.right || app.lid != LID_IDLE ||
                 exporting || pending_valid || register_wait || volume_edit || volume_saving)
            result = "ERR BEEP DISARM AND IDLE\r\n";
        else if (settings.mute || !settings.volume)
            result = "ERR BEEP MUTED\r\n";
        else
            result = speaker_test((uint8_t)x) ? "OK BEEP QUEUED\r\n" : "ERR AUDIO BUSY\r\n";
        serial_send(port, result);
        return;
    }
#endif
    if (!strcmp(v[0], "CANCEL") && n == 1) {
        pending_valid = confirm_wait = register_wait = exporting = false;
        reply(port, "OK CANCEL");
        return;
    }
    if (!strcmp(v[0], "CLEAR") && n == 1) {
        ok = app_clear();
    } else if (!strcmp(v[0], "DISARM") && n == 1) {
        app_stop(F_STOP);
        servo_output(0);
        app.armed = false;
        ok = true;
    } else if (!strcmp(v[0], "ARM") && n == 2 && !strcmp(v[1], "CONFIRM")) {
        ok = app_arm();
        if (ok) {
            app.armed = true;
            app_message("ARMED: bench calibration required");
        }
    } else if (!strcmp(v[0], "MODE") && n == 2) {
        for (unsigned i = 0; i < 6; i++)
            if (!strcmp(v[1], modes[i]))
                ok = change_mode(i);
    } else if (!strcmp(v[0], "MOVE") && n == 3 && number(v[2], 0, 80, &x) && strlen(v[1]) == 1) {
        switch (v[1][0]) {
        case 'F':
            ok = app_motion((int)x, (int)x);
            break;
        case 'B':
            ok = app_motion(-(int)x, -(int)x);
            break;
        case 'L':
            ok = app_motion(-(int)x, (int)x);
            break;
        case 'R':
            ok = app_motion((int)x, -(int)x);
            break;
        default:
            break;
        }
    } else if (!strcmp(v[0], "LINE") && n == 2 && !strcmp(v[1], "MANUAL")) {
        ok = app_line_manual_start();
    } else if (!strcmp(v[0], "LINE") && n == 3 && !strcmp(v[1], "START") &&
               number(v[2], 1, 2, &x)) {
        ok = app_line_start((unsigned)x);
    } else if (!strcmp(v[0], "QUERY") && n == 2 && number(v[1], 1, 64, &x)) {
        User *u = user_id((uint16_t)x);
        if (u) {
            char b[90];
            snprintf(b, sizeof(b), "OK USER %u POINTS %lu COUNT %lu STATE %u", u->id,
                     (unsigned long)u->points, (unsigned long)u->count, u->status);
            reply(port, b);
            return;
        }
    } else if (!strcmp(v[0], "LIGHT") && (n == 1 || n == 2)) {
        if (n == 1)
            ok = devices_light_toggle();
        else if (!strcmp(v[1], "ON"))
            ok = devices_light_set(LIGHT_MANUAL_ON);
        else if (!strcmp(v[1], "OFF"))
            ok = devices_light_set(LIGHT_MANUAL_OFF);
        else if (!strcmp(v[1], "AUTO"))
            ok = devices_light_set(LIGHT_AUTO);
    } else if (!strcmp(v[0], "SENSOR") && n == 3 && number(v[1], 0, 9, &x) &&
               (v[2][0] == '0' || v[2][0] == '1') && !v[2][1]) {
        ok = app_sensor_set((unsigned)x, v[2][0] == '1');
    } else if (!strcmp(v[0], "VOLUME") && n == 2 && number(v[1], 0, 100, &x)) {
        if (!app.moving && !app.left && !app.right && app.lid == LID_IDLE && !exporting &&
            !pending_valid && !register_wait && !volume_edit && !volume_saving &&
            store_state == STORE_READY) {
            if ((uint8_t)x == settings.volume) {
                volume_feedback();
                ok = true;
            } else {
                Transaction t = {0};
                t.type = TX_CONFIG;
                t.settings = settings;
                t.settings.volume = (uint8_t)x;
                if (storage_begin(&t)) {
                    pending = t;
                    pending_valid = volume_saving = true;
                    confirm_wait = false;
                    ok = true;
                }
            }
        }
    } else if ((!strcmp(v[0], "EXPORT") || !strcmp(v[0], "USERS")) && n == 1) {
        ok = !app.moving && !app.left && !app.right && app.lid == LID_IDLE &&
             store_state == STORE_READY && !pending_valid && !exporting;
        if (ok) {
            exporting = true;
            export_users_only = !strcmp(v[0], "USERS");
            export_port = port;
            export_index = 0;
            export_seq = last_seq;
            export_at = millis();
            serial_send(
                port,
                "kind,id,uid_or_seq,role_or_type,state_or_delta,points,count,boot,uptime\r\n");
            return;
        }
    } else if (!strcmp(v[0], "CONFIRM") && n == 1) {
        app_confirm();
        return;
    } else if (!strcmp(v[0], "SELECT") && n == 2 && number(v[1], 1, 64, &x)) {
        ok = user_id((uint16_t)x) != 0;
        if (ok)
            app.selected = (uint16_t)x;
    } else if (!strcmp(v[0], "REGISTER") && n == 1 && app_admin()) {
        register_wait = true;
        register_admin = false;
        app_admin_touch();
        ok = true;
    } else if (!strcmp(v[0], "ADMIN_RECOVER") && n == 1 && setup_valid() &&
               store_state == STORE_READY) {
        register_wait = true;
        register_admin = true;
        ok = true;
    } else if (!strcmp(v[0], "ROLE") && n == 3 && number(v[1], 1, 64, &x) && app_admin()) {
        Transaction t = {0};
        t.type = TX_ROLE;
        t.id = (uint16_t)x;
        t.role = !strcmp(v[2], "ADMIN") ? ROLE_ADMIN : ROLE_USER;
        ok = (!strcmp(v[2], "ADMIN") || !strcmp(v[2], "USER")) && user_id(t.id) &&
             start_pending(&t);
        app_admin_touch();
    } else if ((!strcmp(v[0], "LOST") || !strcmp(v[0], "DELETE") || !strcmp(v[0], "RESTORE")) &&
               n == 2 && number(v[1], 1, 64, &x) && app_admin()) {
        Transaction t = {0};
        t.type = TX_STATUS;
        t.id = (uint16_t)x;
        t.status = !strcmp(v[0], "LOST")     ? USER_LOST
                   : !strcmp(v[0], "DELETE") ? USER_DELETED
                                             : USER_ACTIVE;
        ok = start_pending(&t);
        app_admin_touch();
    } else if (!strcmp(v[0], "REDEEM") && n == 2 && number(v[1], 5, 10, &x) &&
               (x == 5 || x == 10)) {
        prepare_redeem((int)x);
        return;
    } else if (!strcmp(v[0], "SERVO") && n == 2 && number(v[1], 900, 2100, &x)) {
        ok = app_servo_test((unsigned)x);
    } else if (!strcmp(v[0], "CLOSE") && n == 1) {
        ok = app_close();
    } else if (!strcmp(v[0], "OPEN") && n == 1) {
        ok = (app.mode == MODE_MAINTENANCE && app_admin()) ? app_open(0, true) : app_manual_open();
    } else if (!strcmp(v[0], "SET") && n == 3 && number(v[2], -1800, 4095, &x) &&
               (app_admin() || setup_valid())) {
        Transaction t = {0};
        t.type = TX_CONFIG;
        t.settings = settings;
        ok = true;
        if (!strcmp(v[1], "CLOSE"))
            t.settings.close_us = (uint16_t)x;
        else if (!strcmp(v[1], "OPEN"))
            t.settings.open_us = (uint16_t)x;
        else if (!strcmp(v[1], "FULL"))
            t.settings.full_mm = (uint16_t)x;
        else if (!strcmp(v[1], "CLEAR"))
            t.settings.clear_mm = (uint16_t)x;
        else if (!strcmp(v[1], "PWM"))
            t.settings.pwm_max = (uint16_t)x;
        else if (!strcmp(v[1], "ADC_SCALE"))
            t.settings.adc_scale = (uint16_t)x;
        else if (!strcmp(v[1], "LIGHT_ON"))
            t.settings.light_on = (uint16_t)x;
        else if (!strcmp(v[1], "LIGHT_OFF"))
            t.settings.light_off = (uint16_t)x;
        else if (!strcmp(v[1], "ROLL_ZERO"))
            t.settings.roll_zero = (int16_t)x;
        else if (!strcmp(v[1], "PITCH_ZERO"))
            t.settings.pitch_zero = (int16_t)x;
        else if (!strcmp(v[1], "CALIBRATED") && (x == 0 || x == 1))
            t.settings.calibrated = (uint8_t)x;
        else if (!strcmp(v[1], "MUTE") && (x == 0 || x == 1))
            t.settings.mute = (uint8_t)x;
        else if (!strcmp(v[1], "VOLUME") && x >= 0 && x <= 100)
            t.settings.volume = (uint8_t)x;
        else
            ok = false;
        if (ok && t.settings.calibrated && t.settings.open_us == t.settings.close_us)
            ok = false;
        if (ok)
            ok = settings_valid(&t.settings) && start_pending(&t);
        app_admin_touch();
    } else if ((!strcmp(v[0], "CARD_READ") || !strcmp(v[0], "CARD_WRITE")) && n == 1 &&
               app_admin() && !app.moving && app.lid == LID_IDLE) {
        menu = !strcmp(v[0], "CARD_READ") ? 14 : 15;
        app_confirm();
        return;
    }
    reply(port, ok ? "OK" : "ERR ARG/AUTH/BUSY/INTERLOCK");
}
static void export_step(void) {
    if (!exporting)
        return;
    if (last_seq != export_seq || store_state != STORE_READY ||
        elapsed(millis(), export_at, 10000)) {
        exporting = false;
        app_message("EXPORT CANCELLED");
        return;
    }
    char s[180];
    bool send = false;
    if (export_index < 64) {
        User *u = &users[export_index];
        if (u->id) {
            char uid[21];
            for (unsigned i = 0; i < u->uid.len; i++)
                snprintf(uid + i * 2, sizeof(uid) - i * 2, "%02X", u->uid.b[i]);
            snprintf(s, sizeof(s), "USER,%u,%s,%u,%u,%lu,%lu,,\r\n", u->id, uid, u->role, u->status,
                     (unsigned long)u->points, (unsigned long)u->count);
            send = true;
        }
    } else if (!export_users_only && export_index < 64 + 1008) {
        uint8_t r[64];
        if (storage_log(export_index - 64, r)) {
            if (r[14] == TX_CONFIG) {
                snprintf(s, sizeof(s), "CONFIG,,%lu,%u,,,,,\r\n", (unsigned long)get32(r + 4),
                         r[14]);
            } else
                snprintf(s, sizeof(s), "LOG,%u,%lu,%u,%ld,%lu,%lu,%lu,%lu\r\n", get16(r + 12),
                         (unsigned long)get32(r + 4), r[14], (long)(int32_t)get32(r + 16),
                         (unsigned long)get32(r + 20), (unsigned long)get32(r + 24),
                         (unsigned long)get32(r + 28), (unsigned long)get32(r + 32));
            send = true;
        }
    } else {
        if (serial_send(export_port, "END\r\n"))
            exporting = false;
        return;
    }
    if (!send || serial_send(export_port, s)) {
        export_index++;
        export_at = millis();
    }
}
typedef struct {
    bool raw, stable, long_sent;
    uint32_t changed, pressed;
} Button;
static Button keys[3];
static bool combo_sent, keys_enabled;
static uint32_t keys_released_at;
static uint8_t encoder_prev;
static int encoder_sum;
static void button_step(void) {
    uint32_t now = millis();
    if (!dev.mcp || elapsed(now, dev.mcp_at, 50)) {
        keys_enabled = false;
        keys_released_at = combo_at = 0;
        combo_sent = false;
        memset(keys, 0, sizeof(keys));
        return;
    }
    const bool pressed[3] = {
        !(dev.mcp_b & BIT(4)),
        ((dev.mcp_b & BIT(5)) != 0) == (MODE_KEY_ACTIVE_HIGH != 0),
        ((dev.mcp_b & BIT(6)) != 0) == (BACK_KEY_ACTIVE_HIGH != 0)
    };
    /* Held keys at boot (or disconnected active-high inputs pulled up by
       MCP) must not authorize setup. First observe both released for 50ms. */
    if (!keys_enabled) {
        if (!pressed[1] && !pressed[2]) {
            if (!keys_released_at)
                keys_released_at = now;
            keys_enabled = elapsed(now, keys_released_at, 50);
        } else
            keys_released_at = 0;
        if (!keys_enabled) {
            combo_at = 0;
            combo_sent = false;
            memset(keys, 0, sizeof(keys));
            return;
        }
    }
    bool both = pressed[1] && pressed[2];
    if (both) {
        if (!combo_at)
            combo_at = now;
        if (!combo_sent && elapsed(now, combo_at, 3000)) {
            combo_sent = true;
            app_stop(F_STOP);
            local_setup = true;
            setup_at = now;
            if (store_state == STORE_FRESH) {
                if (storage_format()) {
                    register_wait = true;
                    register_admin = true;
                    app_message("INIT: WAIT READY, SCAN ADMIN");
                }
            } else if (store_state == STORE_READY) {
                app_message("LOCAL SETUP: ADMIN_RECOVER");
            } else
                app_message("ERR STORAGE: NO AUTO FORMAT");
        }
    } else {
        combo_at = 0;
        combo_sent = false;
    }
    for (unsigned i = 0; i < 3; i++) {
        Button *k = &keys[i];
        bool raw = pressed[i];
        if (raw != k->raw) {
            k->raw = raw;
            k->changed = now;
        }
        if (k->raw != k->stable && elapsed(now, k->changed, 20)) {
            k->stable = k->raw;
            if (k->stable) {
                k->pressed = now;
                k->long_sent = false;
                if (app_admin())
                    app_admin_touch();
                if (i == 2 && !both) {
                    if (app.moving || app.left || app.right || app.lid != LID_IDLE)
                        app_back();
                    else {
                        volume_cancel();
                        line_ui = false;
                        app_cancel_deposit_arm();
                        card_view = menu_open = false;
                        pending_valid = confirm_wait = register_wait = exporting = false;
                        view = 0;
                        notice[0] = 0;
                        ui_dirty = true;
                    }
                }
            } else if (!k->long_sent && !both && i == 1 && line_ui) {
                if (!(app.mode == MODE_LINE && app.line_free)) {
                    app.line_swap = !app.line_swap;
                    beep(1);
                    ui_dirty = true;
                }
            } else if (!k->long_sent && !both && i == 1 && !volume_edit) {
                menu = (menu + 1) % (sizeof(menus_zh) / sizeof(menus_zh[0]));
                view = 0;
                menu_touch();
            } else if (!k->long_sent && !both && i == 0)
                app_confirm();
        }
        if (k->stable && !k->long_sent && elapsed(now, k->pressed, 800)) {
            k->long_sent = true;
            if (i == 1 && !both)
                app_confirm();
        }
    }
}
static void encoder_step(void) {
    uint8_t v = (uint8_t)((gpio_b() >> 3) & 3);
    static const int8_t table[16] = {0, -1, 1, 0, 1, 0, 0, -1, -1, 0, 0, 1, 0, 1, -1, 0};
    if ((v ^ encoder_prev) == 3)
        encoder_sum = 0;
    else
        encoder_sum += table[(encoder_prev << 2) | v];
    encoder_prev = v;
    if (encoder_sum >= ENCODER_EDGES || encoder_sum <= -ENCODER_EDGES) {
        int d = encoder_sum > 0 ? 1 : -1;
        encoder_sum = 0;
        if (app_admin())
            app_admin_touch();
        if (volume_edit) {
            int next = (int)volume_draft + d;
            if (next < 0) next = 0;
            if (next > 100) next = 100;
            volume_draft = (uint8_t)next;
            audio_volume_preview(volume_draft);
            menu_touch();
            return;
        }
        if (line_ui) {
            int next = (int)app.line_pwm + d * 5;
            if (next < 30) next = 30;
            if (next > 80) next = 80;
            app.line_pwm = (uint8_t)next;
            menu_touch();
            return;
        }
        if (view == 1) {
            record_page = (uint8_t)((record_page + (d > 0 ? 1 : 9)) % 10);
            menu_touch();
            return;
        }
        if (menu == 9 || menu == 10) {
            int id = (int)app.selected + d;
            if (id < 1)
                id = 64;
            if (id > 64)
                id = 1;
            app.selected = (uint16_t)id;
        } else {
            int m = (int)menu + d;
            if (m < 0)
                m = (int)(sizeof(menus_zh) / sizeof(menus_zh[0])) - 1;
            if (m >= (int)(sizeof(menus_zh) / sizeof(menus_zh[0])))
                m = 0;
            menu = (uint8_t)m;
        }
        view = 0;
        menu_touch();
    }
}
static void records_step(void) {
    if (view != 1 || record_scan >= 1008 || store_state != STORE_READY)
        return;
    uint8_t r[64];
    if (storage_log(record_scan++, r)) {
        unsigned pos = 0;
        while (pos < recent_n && get32(recent[pos] + 4) > get32(r + 4))
            pos++;
        if (pos < 10) {
            unsigned end = recent_n < 10 ? recent_n++ : 9;
            for (unsigned i = end; i > pos; i--)
                memcpy(recent[i], recent[i - 1], 64);
            memcpy(recent[pos], r, 64);
        }
    }
}
static const char *tx_type_zh(uint8_t type) {
    switch (type) {
    case TX_REGISTER:
        return ZH_TX_REGISTER;
    case TX_STATUS:
        return ZH_TX_STATUS;
    case TX_DEPOSIT:
        return ZH_TX_DEPOSIT;
    case TX_REDEEM:
        return ZH_TX_REDEEM;
    case TX_CONFIG:
        return ZH_TX_CONFIG;
    case TX_BOOT:
        return ZH_TX_BOOT;
    case TX_ADMIN_RECOVER:
        return ZH_TX_RECOVER;
    case TX_ROLE:
        return ZH_TX_ROLE;
    default:
        return ZH_TX_OTHER;
    }
}
static const char *user_status_zh(uint8_t status) {
    return status == USER_ACTIVE ? ZH_ST_ACTIVE
           : status == USER_LOST ? ZH_ST_LOST
                                 : ZH_ST_DELETED;
}
static void format_faults_zh(uint32_t f, char *out, size_t cap) {
    static const struct {
        uint32_t bit;
        const char *name;
    } table[] = {
        {F_ESTOP, ZH_FLT_ESTOP},         {F_COLLISION, ZH_FLT_COLLISION},
        {F_TILT, ZH_FLT_TILT},           {F_BATTERY, ZH_FLT_BATTERY},
        {F_OBSTACLE, ZH_FLT_OBSTACLE},   {F_LID, ZH_FLT_LID},
        {F_LINE, ZH_FLT_LINE},           {F_MCP, ZH_FLT_MCP},
        {F_MPU, ZH_FLT_MPU},             {F_ADC, ZH_FLT_ADC},
        {F_STOP, ZH_FLT_STOP},           {F_COMMAND, ZH_FLT_COMMAND},
        {F_CLOCK, ZH_FLT_CLOCK},         {F_SCHED, ZH_FLT_SCHED},
    };
    if (!f) {
        snprintf(out, cap, "%s", ZH_HOME_FAULT_OK);
        return;
    }
    unsigned total = 0, shown = 0;
    size_t pos = (size_t)snprintf(out, cap, "%s", ZH_HOME_FAULT_PREFIX);
    for (unsigned i = 0; i < sizeof(table) / sizeof(table[0]); i++) {
        if (!(f & table[i].bit))
            continue;
        total++;
        if (shown < 2 && pos < cap) {
            pos += (size_t)snprintf(out + pos, cap - pos, "%s%s", shown ? " " : "",
                                    table[i].name);
            shown++;
        }
    }
    if (total > shown && pos < cap)
        snprintf(out + pos, cap - pos, "+%u", total - shown);
}
static const char *deposit_reject_reason_zh(void) {
    if (dev.full)
        return ZH_MSG_DEP_REJ_FULL;
    if (dev.adc_valid && dev.vbat_mv < 7000)
        return ZH_MSG_DEP_REJ_BAT;
    if (!app.armed)
        return ZH_MSG_DEP_REJ_ARM;
    if (!settings.calibrated)
        return ZH_MSG_DEP_REJ_CAL;
    if ((app.faults | irq_faults) & ~(F_ESTOP | F_STOP))
        return ZH_MSG_DEP_REJ_FLT;
    if (dev.full_unknown || !dev.range_valid)
        return ZH_MSG_DEP_REJ_RNG;
    return ZH_MSG_DEP_REJ_GEN;
}
static void translate_notice_zh(const char *s, const char **hdr_out, char *body, size_t cap) {
    static const struct {
        const char *en;
        const char *zh;
        uint8_t kind; /* 0=info, 1=ok, 2=err */
    } map[] = {
        {"BUSY CARD IGNORED", ZH_MSG_BUSY_CARD, 2},
        {"ERR AUTH EXPIRED", ZH_MSG_AUTH_EXP, 2},
        {"ALREADY_REGISTERED", ZH_MSG_ALREADY_REG, 0},
        {"CONFIRM REGISTER / BACK", ZH_MSG_CFM_REG, 0},
        {"PENDING CANCELLED BY CARD", ZH_MSG_PEND_CARD, 0},
        {"ADMIN AUTH 60 SECONDS", ZH_MSG_ADMIN_60S, 1},
        {"CONFIRM / BACK CANCEL", ZH_MSG_CFM_OR_BACK, 0},
        {"SCAN USER CARD IN QUERY", ZH_MSG_SCAN_QUERY, 0},
        {"ERR BALANCE OR BUSY", ZH_MSG_BAL_BUSY, 2},
        {"ERR VOLUME BUSY", ZH_MSG_VOL_BUSY, 2},
        {"SAVING VOLUME", ZH_MSG_VOL_SAVING, 0},
        {"ERR VOLUME SAVE", ZH_MSG_VOL_ERR, 2},
        {"ERR CONFIRM EXPIRED/BUSY", ZH_MSG_CFM_EXP_BUSY, 2},
        {"COMMITTING", ZH_MSG_COMMITTING, 0},
        {"ERR TRANSACTION REJECTED", ZH_MSG_TX_REJ, 2},
        {"ERR MODE BUSY", ZH_MSG_MODE_BUSY, 2},
        {"ERR LINE INTERLOCK", ZH_MSG_LINE_LOCK, 2},
        {"SCAN NEW USER CARD", ZH_MSG_SCAN_NEW, 0},
        {"ERR ADMIN REQUIRED", ZH_MSG_ADMIN_REQ, 2},
        {"ERR ADMIN/BUSY", ZH_MSG_ADMIN_BUSY, 2},
        {"ERR CARD BUSY", ZH_MSG_CARD_BUSY, 2},
        {"ERR SOURCE NOT RECOVERED", ZH_MSG_SRC_NOT_REC, 2},
        {"ERR CLOSE INTERLOCK", ZH_MSG_CLOSE_LOCK, 2},
        {"ERR OPEN INTERLOCK", ZH_MSG_OPEN_LOCK, 2},
        {"ERR LIGHT INTERLOCK", ZH_MSG_LIGHT_LOCK, 2},
        {"LIGHT OFF", ZH_MSG_LIGHT_OFF_MAN, 1},
        {"LIGHT OFF AUTO", ZH_MSG_LIGHT_OFF_AUTO, 1},
        {"ERR ARM INTERLOCK", ZH_MSG_ARM_LOCK, 2},
        {"STOP / PENDING CANCELLED", ZH_MSG_STOP_CANCEL, 0},
        {"OK COMMITTED", ZH_MSG_COMMITTED, 1},
        {"ERR STORAGE", ZH_MSG_ERR_STORAGE, 2},
        {"ERR TOO_MANY_ARGS", ZH_MSG_TOO_MANY_ARGS, 2},
        {"OK STOP", ZH_MSG_OK_STOP, 0},
        {"OK CANCEL", ZH_MSG_OK_CANCEL, 0},
        {"ARMED: bench calibration required", ZH_MSG_ARMED, 1},
        {"ERR ARG/AUTH/BUSY/INTERLOCK", ZH_MSG_CMD_ERR, 2},
        {"EXPORT CANCELLED", ZH_MSG_EXPORT_CANCEL, 0},
        {"INIT: WAIT READY, SCAN ADMIN", ZH_MSG_INIT_ADMIN, 0},
        {"LOCAL SETUP: ADMIN_RECOVER", ZH_MSG_LOCAL_RECOVER, 0},
        {"ERR STORAGE: NO AUTO FORMAT", ZH_MSG_NO_AUTO_FMT, 2},
        {"CONFIRM EXPIRED", ZH_MSG_CFM_EXPIRED, 0},
        {"LOW BATTERY", ZH_MSG_LOW_BAT, 2},
        {"BIN FULL", ZH_MSG_BIN_FULL, 2},
        {"ERR BOOT STORAGE", ZH_MSG_BOOT_STO_ERR, 2},
        {"ERR DEPOSIT STORAGE", ZH_MSG_DEP_STO_ERR, 2},
        {"DEPOSIT READY: WAVE NEAR", ZH_MSG_WAVE_TO_OPEN, 1},
    };
    if (!strcmp(s, "ERR DEPOSIT INTERLOCK")) {
        *hdr_out = ZH_NOTICE_ERR_HDR;
        snprintf(body, cap, "%s", deposit_reject_reason_zh());
        return;
    }
    if (!strncmp(s, "VOLUME ", 7)) {
        unsigned v = (unsigned)strtoul(s + 7, 0, 10);
        *hdr_out = ZH_NOTICE_OK_HDR;
        snprintf(body, cap, ZH_MSG_VOL_SAVED_FMT, v);
        return;
    }
    if (!strncmp(s, "MODE ", 5)) {
        for (unsigned i = 0; i < 6; i++) {
            if (!strcmp(s + 5, modes[i])) {
                *hdr_out = ZH_NOTICE_OK_HDR;
                snprintf(body, cap, ZH_MSG_MODE_SW_FMT, modes_zh[i]);
                return;
            }
        }
    }
    if (!strncmp(s, "OK USER ", 8)) {
        char *p1 = 0, *p2 = 0;
        unsigned long uid_num = strtoul(s + 8, &p1, 10);
        if (p1 && !strncmp(p1, " POINTS ", 8)) {
            unsigned long pts = strtoul(p1 + 8, &p2, 10);
            if (p2 && !strncmp(p2, " COUNT ", 7)) {
                unsigned long cnt = strtoul(p2 + 7, 0, 10);
                *hdr_out = ZH_NOTICE_OK_HDR;
                snprintf(body, cap, ZH_MSG_USER_QRY_FMT, (unsigned)uid_num, pts, cnt);
                return;
            }
        }
    }
    for (unsigned i = 0; i < sizeof(map) / sizeof(map[0]); i++) {
        if (!strcmp(s, map[i].en)) {
            *hdr_out = map[i].kind == 1 ? ZH_NOTICE_OK_HDR
                       : map[i].kind == 2 ? ZH_NOTICE_ERR_HDR
                                          : ZH_NOTICE_HDR;
            snprintf(body, cap, "%s", map[i].zh);
            return;
        }
    }
    *hdr_out = ZH_NOTICE_HDR;
    snprintf(body, cap, "%s", s);
}
static unsigned utf8_char_len(const char *s) {
    uint8_t b = (uint8_t)s[0];
    if (!b)
        return 0;
    if (b < 0x80)
        return 1;
    if ((b & 0xe0) == 0xc0 && (s[1] & 0xc0) == 0x80)
        return 2;
    if ((b & 0xf0) == 0xe0 && (s[1] & 0xc0) == 0x80 && (s[2] & 0xc0) == 0x80)
        return 3;
    return 1;
}
static void wrap(unsigned row, unsigned end, const char *s, unsigned max_px) {
    while (*s && row < end) {
        while (*s == ' ' || *s == '\n' || *s == '\r')
            s++;
        if (!*s)
            break;
        unsigned bytes = 0, px = 0, last_space = 0;
        while (s[bytes] && s[bytes] != '\n' && s[bytes] != '\r') {
            unsigned clen = utf8_char_len(s + bytes);
            unsigned cw = clen == 1 ? 8u : 16u;
            if (bytes + clen >= OLED_ROW_BYTES || px + cw > max_px)
                break;
            if (clen == 1 && s[bytes] == ' ')
                last_space = bytes;
            bytes += clen;
            px += cw;
        }
        if (bytes == 0) {
            bytes = utf8_char_len(s);
            if (bytes >= OLED_ROW_BYTES)
                bytes = 1;
        } else if (s[bytes] && s[bytes] != ' ' && s[bytes] != '\n' && s[bytes] != '\r' &&
                   last_space > 0 && (uint8_t)s[bytes] < 0x80) {
            bytes = last_space;
        }
        memcpy(screen[row], s, bytes);
        screen[row][bytes] = 0;
        row++;
        s += bytes;
    }
}
static void environment(unsigned row) {
    if (dev.dht_valid)
        snprintf(screen[row], OLED_ROW_BYTES, ZH_ENV_FMT, dev.temp10 < 0 ? "-" : "",
                 (unsigned)abs(dev.temp10) / 10, (unsigned)abs(dev.temp10) % 10,
                 dev.humidity10 / 10, dev.humidity10 % 10);
    else
        strcpy(screen[row], ZH_ENV_NA);
}
static const char *lid_short_zh(void) {
    if (app.lid == LID_IDLE)
        return ZH_LID_CLOSED;
    if (app.lid == LID_HELD)
        return ZH_LID_HELD_SHORT;
    return ZH_LID_OPEN;
}
static void home(void) {
    strcpy(screen[0], app.armed ? ZH_HOME_HDR_ARM : ZH_HOME_HDR_SAFE);
    snprintf(screen[1], OLED_ROW_BYTES, ZH_HOME_MODE_FMT, modes_zh[app.mode]);
    if (dev.adc_valid && settings.calibrated)
        snprintf(screen[2], OLED_ROW_BYTES, ZH_HOME_BAT_FMT, dev.vbat_mv / 1000,
                 (dev.vbat_mv % 1000) / 10, lid_short_zh());
    else
        snprintf(screen[2], OLED_ROW_BYTES, ZH_HOME_BAT_NA_FMT, lid_short_zh());
    environment(3);
    if (dev.range_valid)
        snprintf(screen[4], OLED_ROW_BYTES, ZH_HOME_DIST_FMT, dev.range_mm,
                 dev.full_unknown ? ZH_FULL_UNKNOWN
                 : dev.full       ? ZH_FULL_YES
                                  : ZH_FULL_NO);
    else
        strcpy(screen[4], ZH_HOME_DIST_NA);
    snprintf(screen[5], OLED_ROW_BYTES,
             dev.light_mode == LIGHT_AUTO ? ZH_HOME_LIGHT_FMT : ZH_HOME_LIGHT_MAN_FMT,
             dev.light_raw, dev.light ? ZH_LIGHT_ON_CHAR : ZH_LIGHT_OFF_CHAR);
    format_faults_zh(app.faults | irq_faults, screen[6], OLED_ROW_BYTES);
    strcpy(screen[7], ZH_HOME_HINT);
}
static void line_ui_screen(void) {
    bool running = app.mode == MODE_LINE && app.line_free;
    uint8_t v = app_line_sensors();
    uint32_t flt = app.faults | irq_faults;
    strcpy(screen[0], !running             ? ZH_LINE_UI_IDLE
                      : app.line_searching ? ZH_LINE_UI_SEARCH
                                           : ZH_LINE_UI_RUN);
    snprintf(screen[1], OLED_ROW_BYTES, ZH_LINE_UI_SNS_FMT, (unsigned)(v & 1u),
             (unsigned)((v >> 1) & 1u), (unsigned)((v >> 2) & 1u),
             app.line_swap ? ZH_LINE_DIR_SWAP : ZH_LINE_DIR_NORM);
    if (running) {
        snprintf(screen[2], OLED_ROW_BYTES, ZH_LINE_UI_OUT_FMT, (unsigned)app.line_pwm,
                 (int)app.left, (int)app.right);
        strcpy(screen[3], ZH_LINE_UI_HINT_RUN);
    } else {
        const char *st = (gpio_b() & BIT(13))                             ? ZH_LINE_ST_ESTOP
                         : ((gpio_b() & BIT(12)) || (flt & F_COLLISION))  ? ZH_LINE_ST_COLL
                         : (flt & F_LINE)                                 ? ZH_LINE_ST_LOST
                         : (flt & ~(F_ESTOP | F_STOP | F_LINE))           ? ZH_LINE_ST_FAULT
                                                                          : ZH_LINE_ST_READY;
        snprintf(screen[2], OLED_ROW_BYTES, ZH_LINE_UI_SPD_FMT, (unsigned)app.line_pwm, st);
        strcpy(screen[3], ZH_LINE_UI_HINT_IDLE);
    }
}
static void menu_screen(void) {
    if (volume_edit) {
        strcpy(screen[0], settings.mute ? ZH_VOL_HDR_MUTE : ZH_VOL_HDR);
        snprintf(screen[1], OLED_ROW_BYTES, ZH_VOL_VAL_FMT, volume_draft);
        strcpy(screen[2], ZH_VOL_SAVE_HINT);
        strcpy(screen[3], ZH_VOL_CANCEL_HINT);
        return;
    }
    snprintf(screen[0], OLED_ROW_BYTES, ZH_MENU_HDR_FMT, (unsigned)menu + 1u, app.selected);
    snprintf(screen[1], OLED_ROW_BYTES, ZH_MENU_ITEM_FMT, menus_zh[menu]);
    strcpy(screen[2], ZH_HINT_BLUE_HOLD);
    strcpy(screen[3], ZH_HINT_RED_BACK);
    if (view == 1) {
        memset(screen, 0, sizeof(screen));
        snprintf(screen[0], OLED_ROW_BYTES, ZH_REC_HDR_FMT, record_page + 1);
        unsigned j = record_page;
        if (j < recent_n) {
            snprintf(screen[1], OLED_ROW_BYTES, ZH_REC_SEQ_FMT,
                     (unsigned long)get32(recent[j] + 4));
            snprintf(screen[2], OLED_ROW_BYTES, ZH_REC_USER_TYPE_FMT, get16(recent[j] + 12),
                     tx_type_zh(recent[j][14]));
            if (recent[j][14] == TX_CONFIG)
                strcpy(screen[3], ZH_REC_CFG_NOTE);
            else
                snprintf(screen[3], OLED_ROW_BYTES, ZH_REC_DELTA_FMT,
                         (long)(int32_t)get32(recent[j] + 16));
        } else {
            strcpy(screen[1], ZH_REC_NONE);
            strcpy(screen[2], ZH_REC_TURN);
            strcpy(screen[3], ZH_HINT_RED_BACK);
        }
    }
    if (view == 2) {
        memset(screen, 0, sizeof(screen));
        strcpy(screen[0], ZH_RANK_HDR);
        uint8_t order[64];
        unsigned count = 0;
        for (unsigned i = 0; i < 64; i++)
            if (users[i].id && users[i].role == ROLE_USER && users[i].status == USER_ACTIVE)
                order[count++] = (uint8_t)i;
        for (unsigned i = 1; i < count; i++)
            for (unsigned j = i; j > 0; j--) {
                User *a = &users[order[j - 1]], *b = &users[order[j]];
                if (a->points > b->points || (a->points == b->points && a->id < b->id))
                    break;
                uint8_t t = order[j];
                order[j] = order[j - 1];
                order[j - 1] = t;
            }
        if (!count) {
            strcpy(screen[1], ZH_RANK_EMPTY);
        } else {
            for (unsigned i = 0; i < 5 && i < count; i++)
                snprintf(screen[i + 1], OLED_ROW_BYTES, ZH_RANK_ROW_FMT, i + 1,
                         users[order[i]].id, (unsigned long)users[order[i]].points);
        }
        strcpy(screen[7], ZH_HINT_RED_BACK);
    }
    if (view == 3) {
        memset(screen, 0, sizeof(screen));
        strcpy(screen[0], ZH_ENV_HDR);
        environment(1);
        snprintf(screen[2], OLED_ROW_BYTES,
                 dev.light_mode == LIGHT_AUTO ? ZH_HOME_LIGHT_FMT : ZH_HOME_LIGHT_MAN_FMT,
                 dev.light_raw, dev.light ? ZH_LIGHT_ON_CHAR : ZH_LIGHT_OFF_CHAR);
        snprintf(screen[3], OLED_ROW_BYTES, ZH_ENV_TILT_FMT, dev.roll10 < 0 ? "-" : "",
                 (unsigned)abs(dev.roll10) / 10, (unsigned)abs(dev.roll10) % 10,
                 dev.pitch10 < 0 ? "-" : "", (unsigned)abs(dev.pitch10) / 10,
                 (unsigned)abs(dev.pitch10) % 10);
    }
}
static void set4(const char *r0, const char *r1, const char *r2, const char *r3) {
    if (r0)
        strcpy(screen[0], r0);
    if (r1)
        strcpy(screen[1], r1);
    if (r2)
        strcpy(screen[2], r2);
    if (r3)
        strcpy(screen[3], r3);
}
static void render_fullscreen(void) {
    switch (fs_kind) {
    case FS_OPEN:
        strcpy(screen[0], ZH_FS_OPEN);
        break;
    case FS_CLOSE:
        strcpy(screen[0], ZH_FS_CLOSE);
        break;
    case FS_TRASH:
        strcpy(screen[0], ZH_FS_TRASH_TOP);
        strcpy(screen[1], ZH_FS_TRASH_BOT);
        break;
    case FS_LIGHT:
        strcpy(screen[0], ZH_FS_LIGHT);
        break;
    case FS_ESTOP:
        strcpy(screen[0], ZH_FS_ESTOP);
        break;
    default:
        break;
    }
}
static void render_lid_held(void) {
    if (app.hold_reason == HOLD_BEAM) {
        set4(ZH_ACT_BLK_HDR, ZH_ACT_BLK_L1, ZH_ACT_BLK_L2, ZH_ACT_CLOSE_MENU_HINT);
    } else if (app.hold_reason == HOLD_FAULT) {
        set4(ZH_ACT_HELD_FLT_HDR, 0, ZH_ACT_HELD_FLT_L2, ZH_ACT_CLOSE_MENU_HINT);
        format_faults_zh(app.faults | irq_faults, screen[1], OLED_ROW_BYTES);
    } else if (app.hold_reason == HOLD_STORAGE) {
        set4(ZH_ACT_HELD_STO_HDR, ZH_ACT_HELD_STO_L1, ZH_ACT_HELD_STO_L2, ZH_ACT_CLOSE_MENU_HINT);
    } else if (app.hold_reason == HOLD_SERVO) {
        set4(ZH_ACT_SERVO_HDR, 0, ZH_ACT_SERVO_L2, ZH_HINT_RED_STOP);
        snprintf(screen[1], OLED_ROW_BYTES, ZH_ACT_SERVO_US_FMT, app.servo);
    } else {
        set4(ZH_ACT_HELD_GEN_HDR, ZH_ACT_HELD_GEN_L1, ZH_ACT_CLOSE_MENU_HINT, ZH_HINT_RED_STOP);
    }
}
static void render_motion_activity(void) {
    if (app.mode == MODE_LINE) {
        set4(ZH_ACT_LINE_HDR, 0, 0, ZH_HINT_RED_STOP);
        snprintf(screen[1], OLED_ROW_BYTES, ZH_ACT_LINE_TGT_FMT, app.target);
        snprintf(screen[2], OLED_ROW_BYTES, ZH_ACT_LINE_PRG_FMT, app.stations, app.target);
        return;
    }
    const char *hdr = (app.left > 0 && app.right > 0)   ? ZH_ACT_MOVE_FWD_HDR
                      : (app.left < 0 && app.right < 0) ? ZH_ACT_MOVE_BACK_HDR
                      : (app.left < app.right)          ? ZH_ACT_MOVE_LEFT_HDR
                                                        : ZH_ACT_MOVE_RIGHT_HDR;
    set4(hdr, 0, ZH_ACT_MOVE_SAFE_L2, ZH_HINT_RED_STOP);
    snprintf(screen[1], OLED_ROW_BYTES, ZH_ACT_MOVE_SPD_FMT, (int)app.left, (int)app.right);
}
static void render_banner(void) {
    switch (banner_kind) {
    case BANNER_NEAR:
        if (banner_near_rej) {
            set4(ZH_ACT_NEAR_HDR, ZH_ACT_NEAR_REJ_L1, 0, ZH_HINT_AUTO_RET);
            wrap(2, 3, deposit_reject_reason_zh(), 128);
        } else {
            set4(ZH_ACT_NEAR_HDR, ZH_ACT_NEAR_DEP_L1, ZH_ACT_NEAR_DEP_L2, ZH_HINT_AUTO_RET);
        }
        break;
    case BANNER_FAULT: {
        const char *hdr = (banner_faults & F_COLLISION) ? ZH_FLT_ALERT_COLL_HDR
                          : (banner_faults & F_OBSTACLE) ? ZH_FLT_ALERT_OBS_HDR
                          : (banner_faults & F_TILT)     ? ZH_FLT_ALERT_TILT_HDR
                          : (banner_faults & F_LINE)     ? ZH_FLT_ALERT_LINE_HDR
                          : (banner_faults & F_COMMAND)  ? ZH_FLT_ALERT_CMD_HDR
                          : (banner_faults & F_BATTERY)  ? ZH_FLT_ALERT_BAT_HDR
                                                         : ZH_FLT_ALERT_LID_HDR;
        set4(hdr, ZH_FLT_ALERT_STOP_L1, ZH_FLT_ALERT_CLR_L2, ZH_HINT_AUTO_RET);
        break;
    }
    default:
        break;
    }
}
static void render(void) {
    uint32_t now = millis();
    uint32_t page = now / 3000;
    memset(screen, 0, sizeof(screen));
    if (!splash_seen && dev.oled) {
        splash_seen = true;
        splash_at = now;
    }
    if (!splash_seen || !elapsed(now, splash_at, 2000)) {
        uint8_t sp = splash_seen && elapsed(now, splash_at, 1000);
        if (sp) {
            strcpy(screen[0], ZH_OWNER_NAME);
            strcpy(screen[4], "3124001415");
        } else {
            strcpy(screen[0], ZH_SPLASH_TOP);
            strcpy(screen[4], ZH_SPLASH_BOT);
        }
        display_splash(sp);
        return;
    } else if (fs_kind == FS_ESTOP && !elapsed(now, fs_at, 1000)) {
        render_fullscreen();
        page = 0;
    } else if (confirm_wait && pending_valid) {
        unsigned remaining = (unsigned)(30 - (now - pending_at) / 1000);
        if (pending.type == TX_REGISTER || pending.type == TX_ADMIN_RECOVER ||
            pending.type == TX_ROLE) {
            snprintf(screen[0], OLED_ROW_BYTES,
                     pending.type == TX_ROLE ? ZH_CFM_ROLE_FMT : ZH_CFM_REG_FMT, remaining);
            snprintf(screen[1], OLED_ROW_BYTES, ZH_CFM_USER_ROLE_FMT, pending.id,
                     pending.role == ROLE_ADMIN ? ZH_ROLE_ADMIN : ZH_ROLE_NORMAL);
        } else {
            snprintf(screen[0], OLED_ROW_BYTES, ZH_CFM_GEN_FMT, remaining);
            if (pending.type == TX_STATUS)
                snprintf(screen[1], OLED_ROW_BYTES, ZH_CFM_USER_ST_FMT, pending.id,
                         user_status_zh(pending.status));
            else if (pending.type == TX_CONFIG)
                strcpy(screen[1], ZH_CFM_SAVE_CFG);
            else
                snprintf(screen[1], OLED_ROW_BYTES, ZH_CFM_REDEEM_FMT, pending.id,
                         -(long)pending.delta);
        }
        strcpy(screen[2], ZH_HINT_BLUE_HOLD);
        strcpy(screen[3], ZH_HINT_RED_CANCEL);
        page = 0;
    } else if (store_state == STORE_BUSY && pending_valid) {
        strcpy(screen[0], ZH_SAVING_HDR);
        strcpy(screen[1], ZH_SAVING_L1);
        strcpy(screen[2], ZH_SAVING_L2);
    } else if (register_wait) {
        strcpy(screen[0], ZH_REG_HDR);
        strcpy(screen[1], register_admin ? ZH_REG_ADMIN : ZH_REG_USER);
        strcpy(screen[2], ZH_REG_SCAN);
        strcpy(screen[3], ZH_HINT_RED_CANCEL);
    } else if (fs_kind != FS_NONE && !elapsed(now, fs_at, 1000)) {
        render_fullscreen();
        page = 0;
    } else if (app.lid == LID_HELD) {
        render_lid_held();
        page = 0;
    } else if (line_ui) {
        line_ui_screen();
        page = 0;
    } else if (app.moving || app.mode == MODE_LINE || app.left || app.right) {
        render_motion_activity();
        page = 0;
    } else if (banner_kind == BANNER_FAULT && !elapsed(now, banner_at, banner_ms)) {
        render_banner();
        page = 0;
    } else if (card_view && (!elapsed(now, activity_at, 6000) || app.deposit_armed)) {
        User *u = user_uid(&last_card);
        if (u) {
            snprintf(screen[0], OLED_ROW_BYTES, ZH_CARD_HDR_FMT,
                     u->role == ROLE_ADMIN ? ZH_ROLE_ADMIN : ZH_ROLE_USER, u->id,
                     user_status_zh(u->status));
            snprintf(screen[1], OLED_ROW_BYTES, ZH_CARD_PTS_FMT, (unsigned long)u->points);
            snprintf(screen[2], OLED_ROW_BYTES, ZH_CARD_CNT_FMT, (unsigned long)u->count);
            if (notice[0]) {
                const char *hdr;
                char body[128];
                translate_notice_zh(notice, &hdr, body, sizeof(body));
                wrap(3, 8, body, 128);
            } else {
                strcpy(screen[3], ZH_CARD_QUERY_OK);
            }
        } else {
            strcpy(screen[0], ZH_CARD_UNKNOWN_HDR);
            if (!notice[0] || !strcmp(notice, "UNKNOWN CARD")) {
                strcpy(screen[1], ZH_CARD_UNKNOWN_L1);
                strcpy(screen[2], ZH_CARD_UNKNOWN_L2);
                strcpy(screen[3], ZH_HINT_AUTO_RET);
            } else {
                const char *hdr;
                char body[128];
                translate_notice_zh(notice, &hdr, body, sizeof(body));
                wrap(1, 7, body, 128);
                strcpy(screen[7], ZH_HINT_AUTO_RET);
            }
        }
        page = (now - activity_at) / 3000;
    } else if (notice[0] && !elapsed(now, notice_at, 6000)) {
        if (!strcmp(notice, "ARRIVED")) {
            strcpy(screen[0], ZH_ACT_ARRIVED_HDR);
            strcpy(screen[1], ZH_ACT_ARRIVED_L1);
            strcpy(screen[2], ZH_ACT_ARRIVED_L2);
            strcpy(screen[3], ZH_HINT_AUTO_RET);
        } else {
            const char *hdr;
            char body[128];
            translate_notice_zh(notice, &hdr, body, sizeof(body));
            strcpy(screen[0], hdr);
            wrap(1, 7, body, 128);
            strcpy(screen[7], ZH_HINT_AUTO_RET);
        }
        page = (now - notice_at) / 2000;
    } else if (menu_open && (volume_edit || !elapsed(now, activity_at, 8000))) {
        menu_screen();
        page = (now - activity_at) / 3000;
    } else if (banner_kind != BANNER_NONE && !elapsed(now, banner_at, banner_ms)) {
        render_banner();
        page = 0;
    } else {
        menu_open = card_view = false;
        banner_kind = BANNER_NONE;
        fs_kind = FS_NONE;
        view = 0;
        home();
    }
    display_panel(screen, page);
}
void app_ui_step(void) {
    uint32_t now = millis();
    if (volume_edit && elapsed(now, activity_at, 30000)) {
        volume_cancel();
        menu_open = false;
        ui_dirty = true;
    }
    if (fs_kind != FS_NONE && elapsed(now, fs_at, 1000)) {
        fs_kind = FS_NONE;
        ui_dirty = true;
    }
    encoder_step();
    if (elapsed(now, button_at, 10)) {
        button_at = now;
        button_step();
    }
    if (local_setup && !setup_valid())
        local_setup = false;
    if (admin_active && !app_admin()) {
        admin_active = false;
        register_wait = false;
    }
    if (register_wait && register_admin && !setup_valid()) {
        register_wait = false;
        app_message("ERR AUTH EXPIRED");
    }
    if (confirm_wait && elapsed(now, pending_at, 30000)) {
        confirm_wait = pending_valid = false;
        app_message("CONFIRM EXPIRED");
    }
    export_step();
    records_step();
    /* Observe live physical activities and trigger 1s full-screen Chinese popups. */
    if (app.lid != prev_lid) {
        if (app.lid == LID_OPENING) {
            card_view = false;
            menu_open = false;
            notice[0] = 0;
            banner_kind = BANNER_NONE;
            trigger_fs(FS_OPEN, now);
        } else if (app.lid == LID_CLOSING) {
            card_view = false;
            menu_open = false;
            notice[0] = 0;
            banner_kind = BANNER_NONE;
            trigger_fs(FS_CLOSE, now);
        } else if (app.lid == LID_BLOCK) {
            trigger_fs(FS_TRASH, now);
        } else if (prev_lid == LID_CLOSING && app.lid == LID_IDLE) {
            notice[0] = 0;
            card_view = false;
        }
        prev_lid = app.lid;
        ui_dirty = true;
    }
    if (app.moving != prev_moving || app.left != prev_left || app.right != prev_right ||
        app.mode != prev_mode) {
        prev_moving = app.moving;
        prev_left = app.left;
        prev_right = app.right;
        prev_mode = app.mode;
        ui_dirty = true;
    }
    if (line_ui) {
        uint8_t lb = (uint8_t)(dev.mcp_b & 7u);
        if (lb != prev_line_bits) {
            prev_line_bits = lb;
            ui_dirty = true;
        }
    }
    bool splash_done = splash_seen && elapsed(now, splash_at, 2000);
    bool estop_raw = (gpio_b() & BIT(13)) != 0;
    if (!splash_done) {
        prev_light = dev.light;
        prev_estop_raw = estop_raw;
        prev_beam_active = app.beam_active;
        prev_faults = app.faults | irq_faults;
        prev_beam_pulse_at = app.beam_pulse_at;
        ui_seeded = true;
    } else {
        /* 1. Emergency stop pressed -> 1s full-screen ESTOP popup. */
        uint32_t cur_faults = app.faults | irq_faults;
        uint32_t added = (cur_faults & ~prev_faults) &
                         (F_ESTOP | F_COLLISION | F_TILT | F_OBSTACLE | F_LINE | F_COMMAND |
                          F_BATTERY | F_LID);
        prev_faults = cur_faults;
        bool estop_pressed = (estop_raw && !prev_estop_raw) || ((added & F_ESTOP) != 0);
        prev_estop_raw = estop_raw;
        if (ui_seeded && estop_pressed) {
            volume_cancel();
            menu_open = false;
            card_view = false;
            notice[0] = 0;
            banner_kind = BANNER_NONE;
            trigger_fs(FS_ESTOP, now);
        } else if (ui_seeded && (added & ~F_ESTOP) && app.lid == LID_IDLE) {
            if (!(line_ui && (added & ~F_ESTOP) == F_LINE)) {
                banner_kind = BANNER_FAULT;
                banner_faults = added & ~F_ESTOP;
                banner_at = now;
                banner_ms = 3500;
                menu_open = false;
            }
            ui_dirty = true;
        }
        /* 2. Trash chute F3 beam triggered -> 1s full-screen TRASH popup. */
        bool beam_rise = app.beam_active && !prev_beam_active;
        prev_beam_active = app.beam_active;
        bool beam_pulse = app.beam_pulse_valid && app.beam_pulse_at != prev_beam_pulse_at;
        if (beam_pulse)
            prev_beam_pulse_at = app.beam_pulse_at;
        if ((beam_rise || beam_pulse) && !app.manual_open && fs_kind != FS_ESTOP && !menu_open &&
            !volume_edit && !confirm_wait && !register_wait) {
            trigger_fs(FS_TRASH, now);
        }
        /* 3. Photoresistor turns white LED ON -> 1s full-screen LIGHTING popup. */
        if (dev.light != prev_light) {
            bool turned_on = dev.light && !prev_light;
            prev_light = dev.light;
            if (ui_seeded && turned_on && fs_kind != FS_ESTOP && !volume_edit && !confirm_wait &&
                !register_wait) {
                trigger_fs(FS_LIGHT, now);
            }
        }
        /* 4. Near sensor detected when blocked by safety interlock -> show reject reason. */
        if (app.near_event) {
            app.near_event = false;
            if (app.lid == LID_IDLE && !app.moving && !menu_open && !volume_edit &&
                !confirm_wait && !register_wait && fs_kind == FS_NONE) {
                banner_kind = BANNER_NEAR;
                banner_near_rej = app.near_rejected;
                banner_at = now;
                banner_ms = 2500;
                ui_dirty = true;
            }
        }
    }
    if (ui_dirty || elapsed(now, ui_at, 200)) {
        ui_dirty = false;
        ui_at = now;
        render();
    }
}
