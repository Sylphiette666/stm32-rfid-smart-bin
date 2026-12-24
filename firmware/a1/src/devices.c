#include "devices.h"
#include "storage.h"
#include "platform.h"
#include <string.h>
#include <math.h>
#include "zh_font.h"
#include "zh_strings.h"
Devices dev;
static uint8_t shadow, display[1024], oled_page, oled_col;
static bool oled_address_phase;
static uint32_t oled_retry_at, mpu_retry_at;
static uint32_t mcp_due, mcp_check_due, mpu_due, adc_due, range_due, dht_due, light_since,
    audio_at, closed_at;
static uint8_t audio_q[4], audio_n, audio_state;
static bool audio_seen, light_candidate, closed_previous;
#if !BUZZER_USE_SPEAKER
static uint32_t beep_at;
static uint8_t beep_left;
static bool beep_on;
#endif
static int8_t volume_preview = -1;
static uint8_t volume_sent = 255;
static uint8_t audio_track;
static uint32_t audio_start_at, volume_at;
static float axf, ayf, azf;
static uint16_t ranges[5];
static uint8_t range_n, range_index, full_hits, clear_hits, range_errors, full_samples;
static volatile uint8_t echo_state, dht_state, dht_bits, dht_bytes[5];
static volatile uint16_t echo_rise, echo_width, dht_edge;
static uint32_t echo_at, dht_start;
enum {
    D_IDLE,
    D_LOW,
    D_RESP_FALL,
    D_RESP_RISE,
    D_FIRST_FALL,
    D_BIT_RISE,
    D_BIT_FALL,
    D_DONE,
    D_ERROR
};
static bool reg_write(uint8_t addr, uint8_t reg, uint8_t val) {
    uint8_t p[2] = {reg, val};
    return i2c_write(addr, p, 2);
}
bool mcp_update(uint8_t mask, uint8_t val) {
    uint8_t next = (uint8_t)((shadow & ~mask) | (val & mask));
    next &= 0x3f;
    if (!dev.mcp || !reg_write(0x20, 0x14, next)) {
        dev.mcp = false;
        motor_off();
        return false;
    }
    shadow = next;
    return true;
}
bool mcp_direction(uint8_t val) {
    uint8_t r;
    if (!mcp_update(15, val) || !i2c_read_reg(0x20, 0x14, &r, 1) || r != shadow) {
        dev.mcp = false;
        motor_off();
        return false;
    }
    return true;
}
void sensor_abort_irq(void) {
    dht_arm(false);
    dht_drive(false);
    dht_state = D_ERROR;
}
void sensor_edge_irq(uint8_t pin, bool high, uint16_t t) {
    if (pin == 1) {
        if (echo_state == 1 && high) {
            echo_rise = t;
            echo_state = 2;
        } else if (echo_state == 2 && !high) {
            echo_width = (uint16_t)(t - echo_rise);
            echo_state = 3;
        }
        return;
    }
    uint16_t dt = (uint16_t)(t - dht_edge);
    switch (dht_state) {
    case D_RESP_FALL:
        if (!high) {
            dht_edge = t;
            dht_state = D_RESP_RISE;
        }
        break;
    case D_RESP_RISE:
        if (high && dt >= 60 && dt <= 110) {
            dht_edge = t;
            dht_state = D_FIRST_FALL;
        } else
            sensor_abort_irq();
        break;
    case D_FIRST_FALL:
        if (!high && dt >= 60 && dt <= 110) {
            dht_edge = t;
            dht_state = D_BIT_RISE;
        } else
            sensor_abort_irq();
        break;
    case D_BIT_RISE:
        if (high && dt >= 35 && dt <= 75) {
            dht_edge = t;
            dht_state = D_BIT_FALL;
        } else
            sensor_abort_irq();
        break;
    case D_BIT_FALL:
        if (high || !((dt >= 15 && dt <= 40) || (dt >= 55 && dt <= 90))) {
            sensor_abort_irq();
            break;
        }
        dht_bytes[dht_bits / 8] = (uint8_t)((dht_bytes[dht_bits / 8] << 1) | (dt >= 55));
        dht_bits++;
        dht_edge = t;
        if (dht_bits == 40) {
            dht_arm(false);
            dht_state = D_DONE;
        } else
            dht_state = D_BIT_RISE;
        break;
    default:
        break;
    }
}
static void dht_step(uint32_t now, bool moving) {
    if (moving || (dev.sensor_off & S_DHT)) {
        if (dht_state != D_IDLE)
            sensor_abort_irq();
        dht_state = D_IDLE;
        if (dev.sensor_off & S_DHT)
            dev.dht_valid = false;
        return;
    }
    if (dht_state == D_IDLE) {
        if (now >= 2000 && elapsed(now, dht_due, 3000)) {
            dht_due = now;
            dht_start = now;
            dht_arm(false);
            dht_drive(true);
            dht_state = D_LOW;
        }
        return;
    }
    if (dht_state == D_LOW) {
        if (elapsed(now, dht_start, 30)) {
            sensor_abort_irq();
            return;
        }
        if (elapsed(now, dht_start, 20)) {
            memset((void *)dht_bytes, 0, 5);
            dht_bits = 0;
            dht_start = now;
            dht_edge = micros16();
            dht_state = D_RESP_FALL;
            dht_arm(true);
            dht_drive(false);
        }
        return;
    }
    if (dht_state == D_DONE) {
        uint8_t sum = (uint8_t)(dht_bytes[0] + dht_bytes[1] + dht_bytes[2] + dht_bytes[3]);
        dev.dht_valid = sum == dht_bytes[4] && dht_bytes[0] <= 100 && (dht_bytes[2] & 127) <= 80;
        if (dev.dht_valid) {
            dev.humidity10 = (uint16_t)(dht_bytes[0] * 10 + dht_bytes[1]);
            dev.temp10 = (int16_t)((dht_bytes[2] & 127) * 10 + (dht_bytes[3] & 127));
            if (dht_bytes[3] & 128)
                dev.temp10 = -dev.temp10;
            dev.dht_at = now;
        }
        dht_state = D_IDLE;
        return;
    }
    if (dht_state == D_ERROR || elapsed(now, dht_start, 6) ||
        (uint16_t)(micros16() - dht_edge) > 150) {
        sensor_abort_irq();
        dev.dht_valid = false;
        dht_state = D_IDLE;
    }
}
static void range_step(uint32_t now, bool allow_full, bool maintenance) {
    if (dev.sensor_off & S_RANGE) {
        echo_state = 0;
        range_n = range_index = full_hits = clear_hits = range_errors = full_samples = 0;
        dev.range_valid = dev.full = dev.full_unknown = false;
        dev.range_mm = 0;
        return;
    }
    /* Range remains live while moving or with the lid open. Only classify
       contents after settling, using five fresh samples from the closed lid. */
    if (!allow_full) {
        full_hits = clear_hits = full_samples = 0;
    }
    if (echo_state == 3) {
        uint16_t w = echo_width;
        echo_state = 0;
        if (w < 110 || w > 24000) {
            range_errors++;
        } else {
            uint16_t mm = (uint16_t)((uint32_t)w * 343 / 2000);
            ranges[range_index++ % 5] = mm;
            if (range_n < 5)
                range_n++;
            range_errors = 0;
            dev.range_at = now;
            dev.range_valid = true;
            if (range_n == 5) {
                uint16_t a[5];
                memcpy(a, ranges, sizeof(a));
                for (unsigned i = 1; i < 5; i++)
                    for (unsigned j = i; j > 0 && a[j] < a[j - 1]; j--) {
                        uint16_t t = a[j];
                        a[j] = a[j - 1];
                        a[j - 1] = t;
                    }
                dev.range_mm = a[2];
                if (allow_full && full_samples < 5)
                    full_samples++;
                if (allow_full && full_samples == 5) {
                    full_hits = a[2] <= settings.full_mm ? (uint8_t)(full_hits + 1) : 0;
                    clear_hits = a[2] >= settings.clear_mm ? (uint8_t)(clear_hits + 1) : 0;
                    if (full_hits >= 5) {
                        dev.full = true;
                        full_hits = 5;
                    }
                    if (clear_hits >= 5) {
                        if (maintenance)
                            dev.full = false;
                        clear_hits = 5;
                    }
                    dev.full_unknown = false;
                }
            }
        }
    }
    if ((echo_state == 1 || echo_state == 2) && elapsed(now, echo_at, 25)) {
        echo_state = 0;
        if (range_errors < 10)
            range_errors++;
    }
    if (range_errors >= 10) {
        full_hits = clear_hits = full_samples = 0;
        dev.full_unknown = true;
        dev.range_valid = false;
    }
    if (!echo_state && elapsed(now, range_due, 100)) {
        range_due = now;
        echo_at = now;
        echo_state = 1;
        trigger_output(true);
        delay_us(10);
        trigger_output(false);
    }
}
static void df_send(uint8_t cmd, uint16_t arg) {
    uint8_t p[10] = {0x7e, 0xff, 6, cmd, 0, (uint8_t)(arg >> 8), (uint8_t)arg, 0, 0, 0xef};
    uint16_t sum = 0;
    for (unsigned i = 1; i < 7; i++)
        sum += p[i];
    sum = (uint16_t)(0 - sum);
    p[7] = (uint8_t)(sum >> 8);
    p[8] = (uint8_t)sum;
    audio_send(p, 10);
}
void audio_queue(uint8_t track, bool priority) {
    if (settings.mute)
        return;
    /* A short user confirmation survives repetitive bench fault announcements.
       Physical stopping/interlocks and the existing 10s audio timeout still run. */
    if (track == 5 && ((audio_state && audio_track == 7) || (audio_n && audio_q[0] == 7)))
        return;
    if (priority) {
        audio_n = 0;
        if (audio_state) {
            df_send(0x16, 0);
            audio_state = 0;
            volume_at = millis(); /* Separate STOP from the next PLAY. */
        }
    }
    for (unsigned i = 0; i < audio_n; i++)
        if (audio_q[i] == track)
            return;
    if (audio_n < 4)
        audio_q[audio_n++] = track;
}
void beep(uint8_t count) {
    if (!count)
        return;
#if BUZZER_USE_SPEAKER
    if (settings.mute || !settings.volume)
        return;
    audio_queue(count >= 2 ? AUDIO_TRACK_BEEP_2 : AUDIO_TRACK_BEEP_1, false);
#else
    beep_left = count;
    beep_on = false;
    beep_at = millis() - 100;
#endif
}
#if BUZZER_USE_SPEAKER
bool speaker_test(uint8_t count) {
    /* Only acknowledge a new, audible request. Never interrupt a user prompt. */
    if ((count != 1 && count != 2) || settings.mute || !settings.volume ||
        volume_preview >= 0 || audio_n || audio_state)
        return false;
    beep(count);
    return true;
}
#endif
void audio_volume_preview(int volume) {
    if (volume >= -1 && volume <= 100)
        volume_preview = (int8_t)volume;
}
static void sound_step(uint32_t now) {
    bool ready = elapsed(now, audio_start_at, 1800);
    unsigned percent = volume_preview >= 0 ? (unsigned)volume_preview : settings.volume;
    uint8_t wanted = (uint8_t)((percent * 30u + 99u) / 100u);
    if (ready && volume_sent != wanted) {
        df_send(6, wanted);
        volume_sent = wanted;
        volume_at = now;
    }
    if (settings.mute) {
#if !BUZZER_USE_SPEAKER
        beep_left = 0;
        buzzer_output(false);
#endif
        audio_n = 0;
        if (audio_state) {
            df_send(0x16, 0);
            audio_state = 0;
            volume_at = now;
        }
    }
#if !BUZZER_USE_SPEAKER
    if (beep_left && elapsed(now, beep_at, 100)) {
        beep_at = now;
        beep_on = !beep_on;
        buzzer_output(beep_on);
        if (!beep_on)
            beep_left--;
    }
#endif
    if (audio_state == 0 && audio_n && ready && elapsed(now, volume_at, 150)) {
        uint8_t t = audio_q[0];
        memmove(audio_q, audio_q + 1, --audio_n);
        df_send(0x12, t);
        audio_track = t;
        audio_at = now;
        audio_state = 1;
        audio_seen = false;
    }
    bool active = (((dev.mcp_a >> 6) & 1) != 0) == AUDIO_BUSY_HIGH;
    if (audio_state) {
        if (active)
            audio_seen = true;
        bool failed =
            elapsed(now, audio_at, 10000) || (!audio_seen && elapsed(now, audio_at, 1500));
        if ((audio_seen && !active) || failed) {
            dev.audio_failed = failed;
            audio_state = 0;
            if (failed)
                volume_sent = 255; /* Reapply after a module reset/timeout. */
            else if (audio_n)
                volume_at = now; /* Allow DFPlayer settle time before next queued track. */
        }
    }
}
/* Original compact 5x7 glyphs. Lowercase maps to uppercase; no external font. */
static const uint8_t letters[26][5] = {{0x7e, 9, 9, 9, 0x7e},
                                       {0x7f, 0x49, 0x49, 0x49, 0x36},
                                       {0x3e, 0x41, 0x41, 0x41, 0x22},
                                       {0x7f, 0x41, 0x41, 0x22, 0x1c},
                                       {0x7f, 0x49, 0x49, 0x49, 0x41},
                                       {0x7f, 9, 9, 9, 1},
                                       {0x3e, 0x41, 0x49, 0x49, 0x7a},
                                       {0x7f, 8, 8, 8, 0x7f},
                                       {0, 0x41, 0x7f, 0x41, 0},
                                       {0x20, 0x40, 0x40, 0x40, 0x3f},
                                       {0x7f, 8, 0x14, 0x22, 0x41},
                                       {0x7f, 0x40, 0x40, 0x40, 0x40},
                                       {0x7f, 2, 4, 2, 0x7f},
                                       {0x7f, 2, 4, 8, 0x7f},
                                       {0x3e, 0x41, 0x41, 0x41, 0x3e},
                                       {0x7f, 9, 9, 9, 6},
                                       {0x3e, 0x41, 0x51, 0x21, 0x5e},
                                       {0x7f, 9, 0x19, 0x29, 0x46},
                                       {0x26, 0x49, 0x49, 0x49, 0x32},
                                       {1, 1, 0x7f, 1, 1},
                                       {0x3f, 0x40, 0x40, 0x40, 0x3f},
                                       {0x1f, 0x20, 0x40, 0x20, 0x1f},
                                       {0x7f, 0x20, 0x18, 0x20, 0x7f},
                                       {0x63, 0x14, 8, 0x14, 0x63},
                                       {3, 4, 0x78, 4, 3},
                                       {0x61, 0x51, 0x49, 0x45, 0x43}};
static const uint8_t digits[10][5] = {
    {0x3e, 0x51, 0x49, 0x45, 0x3e}, {0, 0x42, 0x7f, 0x40, 0},
    {0x62, 0x51, 0x49, 0x49, 0x46}, {0x22, 0x41, 0x49, 0x49, 0x36},
    {0x18, 0x14, 0x12, 0x7f, 0x10}, {0x27, 0x45, 0x45, 0x45, 0x39},
    {0x3e, 0x49, 0x49, 0x49, 0x32}, {1, 0x71, 9, 5, 3},
    {0x36, 0x49, 0x49, 0x49, 0x36}, {0x26, 0x49, 0x49, 0x49, 0x3e}};
static unsigned glyph_column(char c, unsigned col) {
    if (c >= 'a' && c <= 'z') c = (char)(c - 'a' + 'A');
    if (c >= 'A' && c <= 'Z') return letters[c - 'A'][col];
    if (c >= '0' && c <= '9') return digits[c - '0'][col];
    if (c == '-') return 8;
    if (c == '_') return 0x40;
    if (c == '+') return col == 2 ? 0x3e : 8;
    if (c == ':') return col == 2 ? 0x24 : 0;
    if (c == '.') return col == 2 ? 0x40 : 0;
    if (c == '/') return 0x20u >> col;
    if (c == '=') return 0x14;
    if (c == '%') {
        const uint8_t g[5] = {0x63, 0x13, 8, 0x64, 0x63};
        return g[col];
    }
    if (c == '?') {
        const uint8_t g[5] = {2, 1, 0x59, 9, 6};
        return g[col];
    }
    return 0;
}
void display_text(uint8_t row, const char *s) {
    if (row >= 8) return;
    uint8_t *d = display + row * 128;
    memset(d, 0, 128);
    for (unsigned i = 0; i < 21 && s[i]; i++)
        for (unsigned col = 0; col < 5; col++)
            d[i * 6 + col] = (uint8_t)glyph_column(s[i], col);
}
static void set_px(unsigned x, unsigned y, bool on) {
    if (x >= 128 || y >= 64)
        return;
    uint8_t *cell = &display[(y / 8) * 128 + x];
    uint8_t mask = (uint8_t)BIT(y & 7);
    if (on)
        *cell |= mask;
    else
        *cell &= (uint8_t)~mask;
}
static uint16_t utf8_next(const char **p) {
    const uint8_t *s = (const uint8_t *)*p;
    uint8_t b0 = s[0];
    if (!b0)
        return 0;
    if (b0 < 0x80) {
        *p += 1;
        return b0;
    }
    if ((b0 & 0xe0) == 0xc0 && (s[1] & 0xc0) == 0x80) {
        *p += 2;
        return (uint16_t)(((uint16_t)(b0 & 0x1f) << 6) | (s[1] & 0x3f));
    }
    if ((b0 & 0xf0) == 0xe0 && (s[1] & 0xc0) == 0x80 && (s[2] & 0xc0) == 0x80) {
        *p += 3;
        return (uint16_t)(((uint16_t)(b0 & 0x0f) << 12) | ((uint16_t)(s[1] & 0x3f) << 6) |
                          (s[2] & 0x3f));
    }
    *p += 1;
    return '?';
}
static const uint8_t *zh_find(uint16_t code) {
    unsigned lo = 0, hi = ZH_GLYPH_COUNT;
    while (lo < hi) {
        unsigned mid = lo + (hi - lo) / 2;
        uint16_t c = zh_glyphs[mid].code;
        if (c == code)
            return zh_glyphs[mid].col;
        if (c < code)
            lo = mid + 1;
        else
            hi = mid;
    }
    return 0;
}
static bool glyph_pixel(uint16_t code, unsigned cx, unsigned cy, const uint8_t *zh) {
    if (code < 0x80) {
        if (code < 0x20 || code > 0x7e)
            code = '?';
        const uint8_t *g = ascii_8x16[code - 0x20];
        return ((g[(cy >= 8 ? 8 : 0) + cx] >> (cy & 7)) & 1u) != 0;
    }
    if (zh)
        return ((zh[(cy >= 8 ? 16 : 0) + cx] >> (cy & 7)) & 1u) != 0;
    /* Fallback hollow box for any unmapped non-ASCII codepoint. */
    return (cx == 1 || cx == 14 || cy == 1 || cy == 14) && cx >= 1 && cx <= 14 && cy >= 1 &&
           cy <= 14;
}
static void draw_glyph(uint16_t code, unsigned x0, unsigned y0, unsigned w_dst, unsigned h_dst,
                       bool invert) {
    unsigned w_src = code < 0x80 ? 8u : 16u;
    const uint8_t *src = 0;
    if (code < 0x80) {
        if (code < 0x20 || code > 0x7e)
            code = '?';
        src = ascii_8x16[code - 0x20];
    } else {
        src = zh_find(code);
    }
    /* Fast path 1: native 1:1 page-aligned SSD1306 column copy (zero divisions). */
    if (src && w_dst == w_src && h_dst == 16u && (y0 & 7u) == 0 && y0 <= 48u &&
        x0 + w_src <= 128u) {
        uint8_t *p0 = display + (y0 / 8u) * 128u + x0;
        uint8_t *p1 = p0 + 128u;
        if (invert) {
            for (unsigned i = 0; i < w_src; i++) {
                p0[i] &= (uint8_t)~src[i];
                p1[i] &= (uint8_t)~src[w_src + i];
            }
        } else {
            for (unsigned i = 0; i < w_src; i++) {
                p0[i] |= src[i];
                p1[i] |= src[w_src + i];
            }
        }
        return;
    }
    /* Fast path 2: integer 2x / 4x scale (splash & full-screen 64x64 / 32x32). */
    if (src && !invert && (w_dst == w_src * 2u || w_dst == w_src * 4u) &&
        (h_dst == 32u || h_dst == 64u)) {
        unsigned sx_scale = w_dst / w_src;
        unsigned sy_scale = h_dst / 16u;
        for (unsigned sx = 0; sx < w_src; sx++) {
            uint16_t col = (uint16_t)src[sx] | ((uint16_t)src[w_src + sx] << 8);
            if (!col)
                continue;
            unsigned bx = x0 + sx * sx_scale;
            for (unsigned sy = 0; sy < 16u; sy++) {
                if (!(col & BIT(sy)))
                    continue;
                unsigned by = y0 + sy * sy_scale;
                for (unsigned dx = 0; dx < sx_scale; dx++)
                    for (unsigned dy = 0; dy < sy_scale; dy++)
                        set_px(bx + dx, by + dy, true);
            }
        }
        return;
    }
    /* General path: unaligned or compressed overflow rows (hoist X division out of Y loop). */
    for (unsigned dx = 0; dx < w_dst; dx++) {
        unsigned sx = dx * w_src / w_dst;
        for (unsigned dy = 0; dy < h_dst; dy++) {
            unsigned sy = h_dst == 16u ? dy : (dy * 16u / h_dst);
            if (glyph_pixel(code, sx, sy, src))
                set_px(x0 + dx, y0 + dy, !invert);
        }
    }
}
static unsigned text_pixel_width(const char *s) {
    unsigned w = 0;
    const char *p = s;
    uint16_t cp;
    while ((cp = utf8_next(&p)) != 0)
        if (cp >= 0x20)
            w += cp < 0x80 ? 8u : 16u;
    return w;
}
static void big_column(unsigned x, unsigned y, unsigned bits, unsigned height,
                       unsigned sx, unsigned sy) {
    for (unsigned row = 0; row < height; row++)
        if (bits & BIT(row))
            for (unsigned dx = 0; dx < sx; dx++)
                for (unsigned dy = 0; dy < sy; dy++)
                    set_px(x + dx, y + row * sy + dy, true);
}
static void draw_row(const char *raw, unsigned top, unsigned height) {
    bool invert = false, center = false, big = false;
    const char *s = raw;
    if (s[0] == '\x01') {
        invert = true;
        center = true;
        s++;
    } else if (s[0] == '\x02') {
        center = true;
        s++;
    } else if (s[0] == '\x03') {
        big = true;
        center = true;
        s++;
    }
    if (invert) {
        unsigned bar_h = height > 16 ? 16 : height;
        if (bar_h == 16u && (top & 7u) == 0 && top <= 48u) {
            memset(display + (top / 8u) * 128u, 0xff, 256);
        } else {
            for (unsigned y = top; y < top + bar_h && y < 64; y++)
                for (unsigned x = 0; x < 128; x++)
                    set_px(x, y, true);
        }
        set_px(0, top, false);
        set_px(127, top, false);
        set_px(0, top + bar_h - 1, false);
        set_px(127, top + bar_h - 1, false);
    }
    unsigned nat_w = text_pixel_width(s);
    if (!nat_w)
        return;
    if (big && height >= 64 && nat_w * 4 <= 128) {
        unsigned x = (128 - nat_w * 4) / 2;
        const char *p = s;
        uint16_t cp;
        while ((cp = utf8_next(&p)) != 0) {
            if (cp < 0x20)
                continue;
            unsigned cw = cp < 0x80 ? 32u : 64u;
            draw_glyph(cp, x, 0, cw, 64, false);
            x += cw;
        }
        return;
    }
    if (!invert && height >= 32 && nat_w * 2 <= 128) {
        unsigned scale_w = nat_w * 2;
        unsigned count = 0;
        const char *p = s;
        uint16_t cp;
        while ((cp = utf8_next(&p)) != 0)
            if (cp >= 0x20)
                count++;
        /* Give 2-char 32x32 fullscreen rows (e.g. trash/in-bin) balanced breathing room. */
        unsigned gap = (big && count == 2 && scale_w == 64) ? 16u : 0u;
        unsigned x = (128 - (scale_w + gap)) / 2;
        unsigned y = top + (height - 32) / 2;
        p = s;
        while ((cp = utf8_next(&p)) != 0) {
            if (cp < 0x20)
                continue;
            unsigned cw = cp < 0x80 ? 16u : 32u;
            draw_glyph(cp, x, y, cw, 32, false);
            x += cw + gap;
        }
        return;
    }
    unsigned draw_h = height >= 16 ? 16u : height;
    unsigned y = invert ? top : (top + (height - draw_h) / 2);
    if (nat_w <= 128) {
        unsigned x = center ? (128 - nat_w) / 2 : (nat_w <= 124 ? 2u : 0u);
        const char *p = s;
        uint16_t cp;
        while ((cp = utf8_next(&p)) != 0) {
            if (cp < 0x20)
                continue;
            unsigned cw = cp < 0x80 ? 8u : 16u;
            draw_glyph(cp, x, y, cw, draw_h, invert);
            x += cw;
        }
    } else {
        /* Rare overflow fallback: compress horizontally into 126px so no character is clipped. */
        unsigned acc = 0;
        const char *p = s;
        uint16_t cp;
        while ((cp = utf8_next(&p)) != 0) {
            if (cp < 0x20)
                continue;
            unsigned sw = cp < 0x80 ? 8u : 16u;
            unsigned left = 1 + acc * 126 / nat_w;
            unsigned right = 1 + (acc + sw) * 126 / nat_w;
            if (right <= left)
                right = left + 1;
            draw_glyph(cp, left, y, right - left, draw_h, invert);
            acc += sw;
        }
    }
}
void display_panel(const char rows[8][OLED_ROW_BYTES], uint32_t page) {
    memset(display, 0, sizeof(display));
    uint8_t order[8];
    unsigned count = 0;
    for (unsigned i = 0; i < 8; i++)
        if (rows[i][0])
            order[count++] = (uint8_t)i;
    if (!count)
        return;
    unsigned pages = (count + 3) / 4;
    unsigned selected = (unsigned)(page % pages);
    unsigned first = selected * count / pages;
    unsigned lines = (selected + 1) * count / pages - first;
    if (lines == 4) {
        for (unsigned i = 0; i < 4; i++)
            draw_row(rows[order[first + i]], i * 16, 16);
    } else if (lines == 3) {
        const unsigned tops[3] = {0, 22, 44};
        for (unsigned i = 0; i < 3; i++)
            draw_row(rows[order[first + i]], tops[i], 16);
    } else if (lines == 2) {
        if (rows[order[first]][0] == '\x01') {
            draw_row(rows[order[first]], 0, 16);
            draw_row(rows[order[first + 1]], 20, 44);
        } else {
            draw_row(rows[order[first]], 0, 32);
            draw_row(rows[order[first + 1]], 32, 32);
        }
    } else if (rows[order[first]][0] == '\x03') {
        draw_row(rows[order[first]], 0, 64);
    } else {
        draw_row(rows[order[first]], 16, 32);
    }
}
void display_splash(uint8_t page) {
    memset(display, 0, sizeof(display));
    if (page) {
        const char *p = ZH_OWNER_NAME;
        for (unsigned i = 0; i < 3; i++) {
            uint16_t cp = utf8_next(&p);
            draw_glyph(cp, 8 + i * 40, 0, 32, 32, false);
        }
        const char *id = "3124001415";
        for (unsigned i = 0; i < 10; i++)
            for (unsigned x = 0; x < 5; x++)
                big_column(5 + (i * 6 + x) * 2, 36, digits[id[i] - '0'][x], 7, 2, 4);
        return;
    }
    const char *top = ZH_SPLASH_TOP;
    for (unsigned i = 0; i < 2; i++) {
        uint16_t cp = utf8_next(&top);
        draw_glyph(cp, 24 + i * 48, 0, 32, 32, false);
    }
    const char *bot = ZH_SPLASH_BOT;
    for (unsigned i = 0; i < 3; i++) {
        uint16_t cp = utf8_next(&bot);
        draw_glyph(cp, 8 + i * 40, 32, 32, 32, false);
    }
}
static bool oled_start(void) {
#if OLED_SH1106
    const uint8_t init[] = {0,    0xae, 0xd5, 0x80, 0xa8, 0x3f, 0xd3, 0,
                           0x40, 0xad, 0x8b, 0xa1, 0xc8, 0xda, 0x12, 0x81,
                           0x7f, 0xd9, 0x22, 0xdb, 0x35, 0xa4, 0xa6, 0xaf};
#else
    const uint8_t init[] = {0,    0xae, 0xd5, 0x80, 0xa8, 0x3f, 0xd3, 0,    0x40,
                           0x8d, 0x14, 0x20, 2,    0xa1, 0xc8, 0xda, 0x12, 0x81,
                           0x7f, 0xd9, 0xf1, 0xdb, 0x40, 0xa4, 0xa6, 0xaf};
#endif
    /* A power-up NACK or a failed data transfer must restart from page/column zero. */
    oled_page = oled_col = 0;
    oled_address_phase = false;
    return i2c_write(OLED_ADDR, init, sizeof(init));
}
static bool mpu_start(void) {
    uint8_t id;
    return i2c_read_reg(MPU_ADDR, 0x75, &id, 1) && id == 0x68 &&
           reg_write(MPU_ADDR, 0x6b, 1) && reg_write(MPU_ADDR, 0x1c, 0) &&
           reg_write(MPU_ADDR, 0x1a, 3);
}
void display_step(void) {
    if (!dev.oled) {
        uint32_t now = millis();
        if (elapsed(now, oled_retry_at, 1000)) {
            oled_retry_at = now;
            dev.oled = oled_start();
        }
        return;
    }
    uint8_t p[17];
    if (!oled_address_phase) {
        unsigned col = oled_col + (OLED_SH1106 ? 2 : 0);
        uint8_t cmd[4] = {0, (uint8_t)(0xb0 + oled_page), (uint8_t)(col & 15),
                          (uint8_t)(0x10 | (col >> 4))};
        if (!i2c_write(OLED_ADDR, cmd, 4)) {
            dev.oled = false;
            oled_retry_at = millis();
            return;
        }
        oled_address_phase = true;
    } else {
        p[0] = 0x40;
        memcpy(p + 1, display + oled_page * 128 + oled_col, 16);
        if (!i2c_write(OLED_ADDR, p, 17)) {
            dev.oled = false;
            oled_retry_at = millis();
            return;
        }
        oled_col += 16;
        if (oled_col == 128) {
            oled_col = 0;
            oled_page = (oled_page + 1) & 7;
        }
        oled_address_phase = false;
    }
}
void devices_init(void) {
    memset(&dev, 0, sizeof(dev));
    dev.sensor_off = SENSOR_OFF_DEFAULT;
    dev.full_unknown = true;
    uint8_t dirs[2];
    dev.mcp = reg_write(0x20, 5, 0) && reg_write(0x20, 0x0a, 0) && reg_write(0x20, 0x14, 0) &&
              reg_write(0x20, 0x15, 0) && reg_write(0x20, 0, 0x40) && reg_write(0x20, 1, 0x7f) &&
              reg_write(0x20, 0x0c, AUDIO_BUSY_DIVIDER ? 0 : 0x40) &&
              reg_write(0x20, 0x0d, MCP_GPPUB_INIT) &&
              i2c_read_reg(0x20, 0, dirs, 2) && dirs[0] == 0x40 && dirs[1] == 0x7f;
    shadow = 0;
    if (dev.mcp)
        mcp_update(0x10, 0x10);
    oled_retry_at = mpu_retry_at = millis();
    dev.oled = oled_start();
    dev.mpu = mpu_start();
    dev.nor = nor_init();
    rfid_init();
    volume_preview = -1;
    volume_sent = 255;
    audio_start_at = millis();
    volume_at = audio_start_at;
    dht_state = D_IDLE;
}
static void light_levels(uint16_t raw, bool *dark, bool *bright) {
    *dark = LIGHT_DARK_HIGH ? raw >= settings.light_on : raw <= settings.light_on;
    *bright = LIGHT_DARK_HIGH ? raw <= settings.light_off : raw >= settings.light_off;
}
bool devices_light_set(uint8_t mode) {
    if (mode > LIGHT_MANUAL_OFF || !dev.mcp)
        return false;
    bool dark, bright;
    light_levels(dev.light_raw, &dark, &bright);
    bool on = mode == LIGHT_MANUAL_ON    ? true
              : mode == LIGHT_MANUAL_OFF ? false
                                         : (dev.light ? !bright : dark);
    if (!mcp_update(0x20, on ? 0x20 : 0))
        return false;
    dev.light_mode = mode;
    dev.light = on;
    light_candidate = on;
    light_since = millis();
    return true;
}
bool devices_light_toggle(void) {
    if (!dev.mcp)
        return false;
    bool dark, bright;
    light_levels(dev.light_raw, &dark, &bright);
    bool on = !dev.light;
    uint8_t next_mode;
    if (on)
        next_mode =
            (dev.light_mode == LIGHT_MANUAL_OFF && !bright) ? LIGHT_AUTO : LIGHT_MANUAL_ON;
    else
        next_mode =
            (dev.light_mode == LIGHT_MANUAL_ON && !dark) ? LIGHT_AUTO : LIGHT_MANUAL_OFF;
    if (!mcp_update(0x20, on ? 0x20 : 0))
        return false;
    dev.light_mode = next_mode;
    dev.light = on;
    light_candidate = on;
    light_since = millis();
    return true;
}
void devices_step(bool moving, bool lid_closed, bool idle, bool maintenance) {
    uint32_t now = millis();
    if (elapsed(now, dev.dht_at, 6000))
        dev.dht_valid = false;
    sound_step(now);
    dht_step(now, moving);
    if (lid_closed && !closed_previous)
        closed_at = now;
    closed_previous = lid_closed;
    range_step(now, !moving && lid_closed && elapsed(now, closed_at, 500), maintenance);
    if (dev.mcp && elapsed(now, mcp_due, 10)) {
        mcp_due = now;
        uint8_t b[2];
        if (i2c_read_reg(0x20, 0x12, b, 2)) {
            dev.mcp_a = b[0];
            dev.mcp_b = b[1];
            dev.mcp_at = now;
        } else {
            dev.mcp = false;
            motor_off();
        }
        return;
    }
    if (dev.mcp && elapsed(now, mcp_check_due, 40)) {
        mcp_check_due = now;
        uint8_t b[2];
        if (!i2c_read_reg(0x20, 0, b, 2) || b[0] != 0x40 || b[1] != 0x7f) {
            dev.mcp = false;
            motor_off();
        }
        return;
    }
    /* Core USB can arrive before the separately regulated peripheral rail.
       Retry only this sensor; never reset MCP outputs or reformat storage. */
    if (dev.sensor_off & S_MPU) {
        dev.roll10 = dev.pitch10 = 0;
    } else if (!moving && !dev.mpu && elapsed(now, mpu_retry_at, 1000)) {
        mpu_retry_at = now;
        dev.mpu = mpu_start();
        return;
    } else if (dev.mpu && elapsed(now, mpu_due, 20)) {
        mpu_due = now;
        uint8_t b[6];
        if (i2c_read_reg(MPU_ADDR, 0x3b, b, 6)) {
            float a[3];
            for (unsigned i = 0; i < 3; i++)
                a[i] = (float)(int16_t)((uint16_t)b[i * 2] << 8 | b[i * 2 + 1]);
            float norm = a[0] * a[0] + a[1] * a[1] + a[2] * a[2];
            if (norm > 40000000.0f && norm < 900000000.0f) {
                axf += 0.2f * (a[0] - axf);
                ayf += 0.2f * (a[1] - ayf);
                azf += 0.2f * (a[2] - azf);
                dev.roll10 = (int16_t)(atan2f(ayf, azf) * 572.9578f) - settings.roll_zero;
                dev.pitch10 = (int16_t)(atan2f(-axf, sqrtf(ayf * ayf + azf * azf)) * 572.9578f) -
                              settings.pitch_zero;
                dev.mpu_at = now;
            }
        }
        return;
    }
    if (elapsed(now, adc_due, 100)) {
        adc_due = now;
        uint16_t b, l;
        dev.adc_valid = adc_read(1, &b);
        if (dev.adc_valid) {
            /* Exact 32-bit reduction of (b * 3300 * 43 * adc_scale) / (4095 * 10 * 1000). */
            dev.vbat_mv = (uint16_t)((uint32_t)b * 473u * settings.adc_scale / 136500u);
            dev.adc_at = now;
        }
        if (dev.sensor_off & S_LIGHT) {
            dev.light_raw = 0;
            if (dev.light_mode == LIGHT_AUTO && dev.light && dev.mcp && mcp_update(0x20, 0))
                dev.light = false;
            return;
        }
#if LIGHT_DIGITAL
        l = (gpio_b() & 1) ? 4095 : 0;
#else
        if (!adc_read(8, &l))
            return;
#endif
        dev.light_raw = l;
        if (dev.light_mode == LIGHT_AUTO) {
            bool dark, bright;
            light_levels(l, &dark, &bright);
            bool candidate = dev.light ? (!bright) : dark;
            if (candidate != light_candidate) {
                light_candidate = candidate;
                light_since = now;
            }
            if (candidate != dev.light && elapsed(now, light_since, 2000) && dev.mcp) {
                if (mcp_update(0x20, candidate ? 0x20 : 0))
                    dev.light = candidate;
            }
        } else {
            bool wanted = dev.light_mode == LIGHT_MANUAL_ON;
            light_candidate = wanted;
            light_since = now;
            if (wanted != dev.light && dev.mcp && mcp_update(0x20, wanted ? 0x20 : 0))
                dev.light = wanted;
        }
        return;
    }
    if (idle || !moving)
        display_step();
}
