#include "app.h"
#include "devices.h"
#include "storage.h"
#include "platform.h"
#include <string.h>
#include <stdlib.h>
#include <stdio.h>
App app;
static volatile uint32_t heartbeat, beam_change, beam_duration, beam_event;
static volatile bool beam_blocked;
static uint32_t beam_seen, idle_beam_seen, loop_at, control_at, command_at, stopped_at, lid_at,
    lid_clear_at, tilt_at, low_at, obstacle_at, closed_at, line_lost_at, marker_at,
    marker_clear_at, near_at;
static bool tilt_pending, low_pending, obstacle_pending, closed_prev, marker_locked, line_lost,
    marker_pending, marker_clear, boot_submitted, boot_complete, near_pending, near_notified,
    idle_beam_was_blocked;
static uint8_t motor_dir = 255;
static int8_t line_mem_dir;
static int16_t line_prev_err, line_d_filt;
static uint32_t direction_at, line_center_at;
static bool line_was_straight;
static uint16_t ramp_l, ramp_r, servo_start, servo_target, session_user;
static bool convenience_session, beam_ready, transaction_sent;
static uint32_t session_at;
static uint32_t warning_at;
static bool warning_pending, warning_sent, full_announced;
static int abs_i(int v) { return v < 0 ? -v : v; }
static bool level(uint16_t pins, unsigned bit, bool high) {
    return (((pins >> bit) & 1) != 0) == high;
}
static bool lid_closed(void) {
#if LID_USE_SWITCH
    return level(gpio_b(), 14, LID_CLOSED_HIGH);
#else
    return app.lid == LID_IDLE;
#endif
}
static bool near_active(void) {
    return !(dev.sensor_off & S_NEAR) && level(dev.mcp_b, 3, NEAR_ACTIVE_HIGH);
}
void safety_tick_irq(void) {
    uint32_t now = millis();
    if (app.moving && elapsed(now, heartbeat, 10)) {
        motor_off();
        irq_faults |= F_SCHED;
    }
    if (app.moving && app.mode == MODE_MANUAL && elapsed(now, command_at, 300)) {
        motor_off();
        irq_faults |= F_COMMAND;
    }
    bool b = !(dev.sensor_off & S_BEAM) && level(gpio_a(), 12, BEAM_ACTIVE_HIGH);
    if (b != beam_blocked) {
        if (!b) {
            beam_duration = now - beam_change;
            beam_event++;
        }
        beam_change = now;
        beam_blocked = b;
    }
}
void app_message(const char *s) {
    serial_notify(s);
    serial_notify("\r\n");
    app_notice(s);
}
void app_stop(uint32_t fault) {
    motor_off();
    app.left = app.right = 0;
    ramp_l = ramp_r = 0;
    motor_dir = 255;
    line_mem_dir = 0;
    line_prev_err = line_d_filt = 0;
    line_was_straight = false;
    if (app.moving)
        stopped_at = millis();
    app.moving = false;
    app.line_free = false;
    app.line_searching = false;
    app.faults |= fault;
    if (app.mode == MODE_LINE)
        app.mode = MODE_DEPOSIT;
}
static uint32_t conditions(void) {
    uint32_t f = 0;
    uint32_t now = millis();
    uint16_t b = gpio_b(), off = dev.sensor_off;
    if (b & BIT(13))
        f |= F_ESTOP;
    if (!(off & S_COLL) && (b & BIT(12)))
        f |= F_COLLISION;
    if (!clock_ok)
        f |= F_CLOCK;
    if (!dev.mcp || elapsed(now, dev.mcp_at, 50))
        f |= F_MCP;
    if (!(off & S_MPU)) {
        if (!dev.mpu || elapsed(now, dev.mpu_at, 200))
            f |= F_MPU;
        if (abs_i(dev.roll10) > 100 || abs_i(dev.pitch10) > 100)
            f |= F_TILT;
    }
    if (!dev.adc_valid || elapsed(now, dev.adc_at, 300))
        f |= F_ADC;
    if (dev.vbat_mv < 7000)
        f |= F_BATTERY;
    if (!(off & S_OBS) && level(b, 8, OBSTACLE_ACTIVE_HIGH))
        f |= F_OBSTACLE;
    if (!lid_closed() || !elapsed(now, closed_at, 100))
        f |= F_LID;
    return f;
}
bool app_clear(void) {
    bool held = app.lid == LID_HELD;
    uint32_t f = conditions();
    if (held)
        f &= ~F_LID;
    if (f || (app.lid != LID_IDLE && !held) || !clear_irq_faults())
        return false;
    app_stop(0);
    app.faults = held ? F_LID : 0;
    return true;
}
bool app_arm(void) {
    /* E-stop and STOP latch lock out wheel motion (can_move/motor_output),
       while allowing lid operation to be armed when no hardware fault is active. */
    uint32_t non_stop = (app.faults | irq_faults) & ~(F_ESTOP | F_STOP);
    if (!clock_ok || !dev.mcp || !dev.adc_valid || dev.vbat_mv < 7000 ||
        (!(dev.sensor_off & S_COLL) && (gpio_b() & BIT(12))) ||
        non_stop || app.moving || app.left || app.right)
        return false;
    app.armed = true;
    return true;
}
static bool can_move(void) {
    uint32_t current = conditions();
    /* Start/recovery requires <10 degrees and >=7.0 V; moving uses the
       independently timed 18-degree / 6.6 V stop policies in safety_step. */
    if (app.moving)
        current &= F_ESTOP | F_COLLISION | F_CLOCK | F_MCP | F_MPU | F_ADC | F_LID;
    bool ready = app.line_free ? true : (settings.calibrated && !dev.full_unknown);
    return app.armed && ready && boot_complete && !app.faults && !irq_faults &&
           !current && app.lid == LID_IDLE && app.mode != MODE_MAINTENANCE &&
           store_state == STORE_READY;
}
bool app_motion(int l, int r) {
    if (!can_move() || app.mode != MODE_MANUAL || abs_i(l) > settings.pwm_max ||
        abs_i(r) > settings.pwm_max)
        return false;
    app.left = (int16_t)l;
    app.right = (int16_t)r;
    command_at = millis();
    return true;
}
static void safety_step(uint32_t now) {
    uint16_t b = gpio_b(), off = dev.sensor_off;
    bool closed = lid_closed();
    if (closed && !closed_prev)
        closed_at = now;
    closed_prev = closed;
    app.faults |= irq_faults;
    if (!clock_ok)
        app.faults |= F_CLOCK;
    bool tilt = !(off & S_MPU) && (abs_i(dev.roll10) >= 180 || abs_i(dev.pitch10) >= 180);
    if (tilt && !tilt_pending)
        tilt_at = now;
    tilt_pending = tilt;
    if (tilt && elapsed(now, tilt_at, 200))
        app.faults |= F_TILT;
    bool low = dev.adc_valid && dev.vbat_mv <= 6600;
    if (low && !low_pending)
        low_at = now;
    low_pending = low;
    if (low && (dev.vbat_mv <= 6000 || elapsed(now, low_at, 1000)))
        app.faults |= F_BATTERY;
    bool obstacle = !(off & S_OBS) && level(b, 8, OBSTACLE_ACTIVE_HIGH);
    if (obstacle && !obstacle_pending)
        obstacle_at = now;
    obstacle_pending = obstacle;
    if (obstacle && elapsed(now, obstacle_at, 20) && app.moving)
        app.faults |= F_OBSTACLE;
    if (app.moving) {
        if (!dev.mcp || elapsed(now, dev.mcp_at, 50))
            app.faults |= F_MCP;
        if (!(off & S_MPU) && (!dev.mpu || elapsed(now, dev.mpu_at, 200)))
            app.faults |= F_MPU;
        if (!dev.adc_valid || elapsed(now, dev.adc_at, 300))
            app.faults |= F_ADC;
        if (!closed)
            app.faults |= F_LID;
    }
    if (app.lid != LID_IDLE && app.lid != LID_HELD) {
        if (!dev.mcp || elapsed(now, dev.mcp_at, 50))
            app.faults |= F_MCP;
        if (!dev.adc_valid || elapsed(now, dev.adc_at, 300))
            app.faults |= F_ADC;
    }
    if (app.faults) {
        app_stop(0);
        if ((app.faults & ~(F_ESTOP | F_STOP)) && app.lid != LID_IDLE && app.lid != LID_HELD) {
            servo_output(0);
            app.lid = LID_HELD;
            app.manual_open = false;
            app.hold_reason = HOLD_FAULT;
            app_message("LID HELD: inspect, use CLOSE");
        }
    }
    /* Idle faults remain visible and enforce every existing interlock.
       Speech is emitted by user operations, not a repeating background alarm. */
    bool warning = dev.adc_valid && dev.vbat_mv <= 7000;
    if (warning && !warning_pending)
        warning_at = now;
    warning_pending = warning;
    if (!warning)
        warning_sent = false;
    if (warning && !warning_sent && elapsed(now, warning_at, 3000)) {
        warning_sent = true;
        app_message("LOW BATTERY");
    }
    if (dev.full && !full_announced) {
        app_message("BIN FULL");
    }
    full_announced = dev.full;
}
static uint16_t ramp(uint16_t v, uint16_t target, uint16_t step) {
    if (v < target)
        return (uint16_t)(v + step > target ? target : v + step);
    if (v > target)
        return (uint16_t)(v < target + step ? target : v - step);
    return v;
}
static int clamp_i(int v, int lo, int hi) {
    return v < lo ? lo : v > hi ? hi : v;
}
static void motion_step(uint32_t now) {
    if (app.mode == MODE_MANUAL && (app.left || app.right) && elapsed(now, command_at, 300)) {
        app_stop(F_COMMAND);
        return;
    }
    if (!app.left && !app.right) {
        if (app.moving)
            app_stop(0);
        return;
    }
    if (!can_move()) {
        app_stop(F_COMMAND);
        return;
    }
    int l = MOTOR_LEFT_INVERT ? -app.left : app.left,
        r = MOTOR_RIGHT_INVERT ? -app.right : app.right;
#if MOTOR_SWAP_LR
    int ch_a = r, ch_b = l;
#else
    int ch_a = l, ch_b = r;
#endif
    uint8_t da = (uint8_t)(ch_a > 0 ? 1 : ch_a < 0 ? 2 : 0);
    uint8_t db = (uint8_t)(ch_b > 0 ? 4 : ch_b < 0 ? 8 : 0);
    /* During line following, keep the idle wheel's bridge direction latched so
       zero-speed inner-wheel braking never interrupts the outer wheel. */
    if (app.mode == MODE_LINE && motor_dir != 255) {
        if (!da && (motor_dir & 3u))
            da = motor_dir & 3u;
        if (!db && (motor_dir & 12u))
            db = motor_dir & 12u;
    }
    uint8_t d = (uint8_t)(da | db);
    if (d != motor_dir) {
        motor_off();
        ramp_l = ramp_r = 0;
        if (!mcp_direction(d)) {
            app_stop(F_MCP);
            return;
        }
        motor_dir = d;
        direction_at = now;
    }
    uint32_t dead_ms = app.mode == MODE_LINE ? 20u : 100u;
    if (!elapsed(now, direction_at, dead_ms))
        return;
    uint16_t step = app.mode == MODE_LINE ? 15u : 1u;
    ramp_l = ramp(ramp_l, (uint16_t)abs_i(ch_a), step);
    ramp_r = ramp(ramp_r, (uint16_t)abs_i(ch_b), step);
    if (!motor_output(ramp_l, ramp_r)) {
        app_stop(irq_faults ? irq_faults : F_COMMAND);
        return;
    }
    app.moving = true;
}
uint8_t app_line_sensors(void) {
    if (dev.sensor_off & S_LINE)
        return 0;
    uint8_t raw = dev.mcp_b & 7;
    uint8_t v = (uint8_t)(LINE_ACTIVE_HIGH ? raw : (raw ^ 7)); /* bit0=L, bit1=C, bit2=R */
    if (app.line_swap)
        v = (uint8_t)(((v & 1) << 2) | (v & 2) | ((v & 4) >> 2));
    return v;
}
/* 3-sensor discrete PD + last-direction pivot spin & sweep recovery
   (patterns from Robotron_Line_Follower / Line_follower_V2 / 3-IR memory recovery). */
static void line_step(uint32_t now) {
    if (app.mode != MODE_LINE)
        return;
    if (!can_move()) {
        app_stop(F_LINE);
        return;
    }
    uint8_t v = app_line_sensors();
#ifdef BOARD_C1_100
    int base = (int)app.line_pwm;
#else
    int base = app.line_free ? (int)app.line_pwm : (settings.pwm_max > 25 ? 25 : settings.pwm_max);
#endif
    int spin = clamp_i(base + 5, 48, 68);
    if (v == 0) {
        if (!line_lost) {
            line_lost = true;
            line_lost_at = now;
        }
        app.line_searching = true;
        uint32_t lost_ms = now - line_lost_at;
        uint32_t max_ms = app.line_free ? 6000u : 2500u;
        if (lost_ms >= max_ms) {
            app_stop(F_LINE);
            return;
        }
        int8_t pref = line_mem_dir ? line_mem_dir : -1;
        int8_t dir;
        if (!line_was_straight && line_mem_dir != 0) {
            /* Curve overshoot: pivot immediately in remembered direction, then sweep opposite. */
            dir = (lost_ms < 1600u || lost_ms >= 4000u) ? pref : (int8_t)(-pref);
        } else {
            /* Straight gap or unaligned start: cross brief gap, then oscillating sweep search. */
            if (lost_ms < 120u) {
                app.left = (int16_t)base;
                app.right = (int16_t)base;
                return;
            }
            dir = (lost_ms < 750u || (lost_ms >= 2100u && lost_ms < 4000u)) ? pref
                                                                           : (int8_t)(-pref);
        }
        if (dir < 0) {
            app.left = (int16_t)(-spin);
            app.right = (int16_t)spin;
        } else {
            app.left = (int16_t)spin;
            app.right = (int16_t)(-spin);
        }
        return;
    }
    line_lost = false;
    app.line_searching = false;
    if (v == 5 && !app.line_free) {
        app_stop(F_LINE);
        return;
    }
    if (v == 7 && !app.line_free) {
        if (!marker_pending)
            marker_at = now;
        marker_pending = true;
        marker_clear = false;
        if (!marker_locked && elapsed(now, marker_at, 80)) {
            marker_locked = true;
            app.stations++;
            if (app.stations >= app.target) {
                app_stop(0);
                app.mode = MODE_DEPOSIT;
                app_message("ARRIVED");
                return;
            }
        }
    } else {
        marker_pending = false;
        if (v == 2) {
            if (!marker_clear)
                marker_clear_at = now;
            marker_clear = true;
            if (elapsed(now, marker_clear_at, 300))
                marker_locked = false;
        } else {
            marker_clear = false;
        }
    }
    int16_t err = line_prev_err;
    if (v == 2) {
        if (line_prev_err != 0)
            line_center_at = now;
        else if (elapsed(now, line_center_at, 400))
            line_was_straight = true;
        err = 0;
    } else if (v == 3) {
        err = -10;
        line_mem_dir = -1;
        line_was_straight = false;
    } else if (v == 1) {
        err = -22;
        line_mem_dir = -1;
        line_was_straight = false;
    } else if (v == 6) {
        err = 10;
        line_mem_dir = 1;
        line_was_straight = false;
    } else if (v == 4) {
        err = 22;
        line_mem_dir = 1;
        line_was_straight = false;
    } else if (v == 7) {
        err = 0;
    }
    if (err != line_prev_err)
        line_d_filt = (int16_t)((err - line_prev_err) * 10);
    else
        line_d_filt = (int16_t)((line_d_filt * 7) / 10);
    line_prev_err = err;
    if (v == 2 || v == 7) {
        int d_corr = clamp_i(line_d_filt / 25, -12, 12);
        app.left = (int16_t)clamp_i(base + d_corr, 30, 80);
        app.right = (int16_t)clamp_i(base - d_corr, 30, 80);
    } else if (v == 3 || v == 6) {
        int corr = (base * 28) / 100 + abs_i(line_d_filt) / 25;
        int outer = clamp_i(base + corr / 2, 35, 80);
        int inner = base - corr;
        if (inner < 25)
            inner = 0;
        app.left = (int16_t)(err < 0 ? inner : outer);
        app.right = (int16_t)(err < 0 ? outer : inner);
    } else if (v == 1 || v == 4) {
        int outer = clamp_i(base + 18, 45, 80);
        app.left = (int16_t)(err < 0 ? 0 : outer);
        app.right = (int16_t)(err < 0 ? outer : 0);
    } else {
        /* v == 5 (L+R simultaneous): glide straight at base without faulting in manual debug. */
        app.left = (int16_t)base;
        app.right = (int16_t)base;
    }
}
static void lid_begin(uint16_t target, uint8_t state) {
    servo_start = app.servo ? app.servo : settings.close_us;
    servo_target = target;
    lid_at = millis();
    app.lid = state;
}
static bool can_open_lid(uint16_t id, bool convenience) {
    bool maintenance = app.mode == MODE_MAINTENANCE && app_admin();
    uint32_t lid_faults = (app.faults | irq_faults) & ~(F_ESTOP | F_STOP);
    if (!app.armed || !settings.calibrated || !boot_complete || app.moving || app.left ||
        app.right || !elapsed(millis(), stopped_at, 500) || lid_faults || !dev.mcp ||
        !dev.adc_valid || dev.vbat_mv < 7000 ||
        (!(dev.sensor_off & S_RANGE) && !maintenance &&
         (dev.full || dev.full_unknown || !dev.range_valid ||
          elapsed(millis(), dev.range_at, 2000))) ||
        store_state != STORE_READY || app.lid != LID_IDLE || !lid_closed())
        return false;
    if (!convenience) {
        User *u = user_id(id);
        if (!u || u->status != USER_ACTIVE || u->points >= POINTS_MAX || u->count == UINT32_MAX ||
            !dev.rfid)
            return false;
    }
    return true;
}
void app_cancel_deposit_arm(void) {
    app.deposit_armed = false;
    app.deposit_armed_user = 0;
}
bool app_arm_deposit(uint16_t id) {
    if (app.mode != MODE_DEPOSIT || !can_open_lid(id, false))
        return false;
    app.deposit_armed = true;
    app.deposit_armed_user = id;
    app.deposit_armed_at = millis();
    near_notified = false;
    return true;
}
bool app_open(uint16_t id, bool convenience) {
    if (!can_open_lid(id, convenience))
        return false;
    app.deposit_armed = false;
    app.deposit_armed_user = 0;
    session_user = id;
    convenience_session = convenience;
    transaction_sent = false;
    beam_ready = false;
    beam_seen = beam_event;
    app.session_user = id;
    app.convenience = convenience;
    app.manual_open = false;
    app.deposit_ok = false;
    app.deposit_timeout = false;
    app.hold_reason = HOLD_NONE;
    app.lid_closed_event = false;
    app.beam_pulse_valid = false;
    lid_clear_at = millis();
    lid_begin(settings.open_us, LID_OPENING);
    audio_queue(2, false);
    return true;
}
bool app_manual_open(void) {
    uint32_t lid_faults = (app.faults | irq_faults) & ~(F_ESTOP | F_STOP);
    if (!app.armed || !settings.calibrated || !boot_complete || app.moving || app.left ||
        app.right || !elapsed(millis(), stopped_at, 500) || lid_faults || !dev.mcp ||
        !dev.adc_valid || dev.vbat_mv < 7000 || store_state != STORE_READY ||
        app.lid != LID_IDLE || !lid_closed())
        return false;
    app.deposit_armed = false;
    app.deposit_armed_user = 0;
    session_user = 0;
    convenience_session = true;
    transaction_sent = false;
    beam_ready = false;
    beam_seen = beam_event;
    app.session_user = 0;
    app.convenience = true;
    app.manual_open = true;
    app.deposit_ok = false;
    app.deposit_timeout = false;
    app.hold_reason = HOLD_NONE;
    app.lid_closed_event = false;
    app.beam_pulse_valid = false;
    lid_clear_at = millis();
    lid_begin(settings.open_us, LID_OPENING);
    beep(1);
    return true;
}
static void lid_step(uint32_t now) {
    switch (app.lid) {
    case LID_IDLE: {
        if (app.deposit_armed &&
            (app.mode != MODE_DEPOSIT || !can_open_lid(app.deposit_armed_user, false) ||
             (int32_t)(now - app.deposit_armed_at) >= 15000)) {
            app_cancel_deposit_arm();
        }
        bool near = near_active();
        if (near && !near_pending) {
            near_at = now;
            near_notified = false;
        }
        near_pending = near;
        if (near && elapsed(now, near_at, 300)) {
            if (app.mode == MODE_DEPOSIT && app.deposit_armed) {
                if (!app_open(app.deposit_armed_user, false) && !near_notified) {
                    near_notified = true;
                    app.near_event = true;
                    app.near_rejected = true;
                }
            } else if (app.mode == MODE_CONVENIENCE) {
                if (!app_open(0, true) && !near_notified) {
                    near_notified = true;
                    app.near_event = true;
                    app.near_rejected = true;
                }
            } else if (!near_notified) {
                near_notified = true;
                app.near_event = true;
                app.near_rejected = false;
            }
        }
        break;
    }
    case LID_OPENING:
    case LID_CLOSING: {
        int32_t raw_dt = (int32_t)(now - lid_at);
        uint32_t dt = raw_dt < 0 ? 0u : (uint32_t)raw_dt;
        if (dt > 1200)
            dt = 1200;
        app.servo = (uint16_t)((int32_t)servo_start +
                               ((int32_t)servo_target - servo_start) * (int32_t)dt / 1200);
        servo_output(app.servo);
        if (app.lid == LID_OPENING && dt == 1200) {
            app.lid = LID_WAIT;
            session_at = now;
            app.session_at = now;
            lid_clear_at = now;
            beam_seen = beam_event;
        } else if (app.lid == LID_CLOSING) {
            if (beam_blocked) {
                servo_output(0);
                app.lid = LID_HELD;
                app.manual_open = false;
                app.hold_reason = HOLD_BEAM;
                app_message("BEAM BLOCKED / LID HELD");
            } else if (dt == 1200 &&
                       (!LID_USE_SWITCH || (lid_closed() && elapsed(now, closed_at, 100)))) {
                app.lid = LID_IDLE;
                app.manual_open = false;
                app.hold_reason = HOLD_NONE;
                app.lid_closed_event = true;
                app.lid_closed_event_at = now;
                servo_output(0);
                stopped_at = now;
            } else if (elapsed(now, lid_at, 2200)) {
                app.faults |= F_LID;
                servo_output(0);
                app.lid = LID_HELD;
                app.manual_open = false;
                app.hold_reason = HOLD_FAULT;
            }
        }
        break;
    }
    case LID_WAIT:
        if (app.mode == MODE_MAINTENANCE || app.manual_open)
            break;
        if (convenience_session) {
            if (beam_event != beam_seen) {
                beam_seen = beam_event;
                if (beam_duration >= 30 && beam_duration <= 2000) {
                    app.beam_pulse_valid = true;
                    app.beam_pulse_at = now;
                }
            }
            if (near_active() || beam_blocked)
                lid_clear_at = now;
            else if (elapsed(now, lid_clear_at, 2000)) {
                lid_begin(settings.close_us, LID_CLOSING);
            }
            break;
        }
        if (!beam_ready) {
            if (beam_blocked)
                lid_clear_at = now;
            else if (elapsed(now, lid_clear_at, 200)) {
                beam_ready = true;
                beam_seen = beam_event;
            }
        } else if (beam_event != beam_seen) {
            beam_seen = beam_event;
            uint32_t duration = beam_duration;
            if (duration >= 30 && duration <= 2000) {
                app.lid = LID_BLOCK;
                app.beam_pulse_valid = true;
                app.beam_pulse_at = now;
                lid_clear_at = now;
            }
        }
        if (beam_blocked && elapsed(now, beam_change, 2000)) {
            app.lid = LID_HELD;
            app.hold_reason = HOLD_BEAM;
            app_message("BLOCKED: CLEAR THEN CLOSE");
        } else if (elapsed(now, session_at, 10000) && !beam_blocked) {
            app.lid = LID_DELAY;
            app.deposit_timeout = true;
            lid_at = now;
            app_message("NO DEPOSIT");
        }
        break;
    case LID_BLOCK:
        if (beam_blocked) {
            app.lid = LID_WAIT;
            break;
        }
        if (elapsed(now, lid_clear_at, 100)) {
            Transaction t = {0};
            t.type = TX_DEPOSIT;
            t.id = session_user;
            t.delta = 1;
            if (!transaction_sent && storage_begin(&t)) {
                transaction_sent = true;
                app.lid = LID_COMMIT;
            } else {
                app.lid = LID_HELD;
                app.hold_reason = HOLD_STORAGE;
                app_message("ERR STORAGE / NO CREDIT");
            }
        }
        break;
    case LID_COMMIT:
        break;
    case LID_DELAY:
        if (beam_blocked || near_active())
            lid_at = now;
        else if (elapsed(now, lid_at, 2000))
            lid_begin(settings.close_us, LID_CLOSING);
        break;
    case LID_HELD:
        break;
    default:
        break;
    }
}
void app_init(void) {
    memset(&app, 0, sizeof(app));
    dev.sensor_off = SENSOR_OFF_DEFAULT;
    app.line_pwm = LINE_DEFAULT_PWM;
    app.line_swap = LINE_SWAP_LR != 0;
    line_mem_dir = 0;
    line_prev_err = line_d_filt = 0;
    line_was_straight = false;
    app_ui_init();
    app.mode = MODE_DEPOSIT;
    app.servo = 0;
    heartbeat = millis();
    loop_at = millis();
    beam_change = millis();
    beam_blocked = level(gpio_a(), 12, BEAM_ACTIVE_HIGH);
    idle_beam_seen = beam_event;
    idle_beam_was_blocked = beam_blocked;
    near_pending = near_notified = false;
    closed_prev = lid_closed();
    closed_at = millis() - 1000u;
    stopped_at = millis();
    motor_off();
    servo_output(0);
    app_message(BOOT_PREFIX FW_VERSION " / DISARMED");
    char s[80];
    snprintf(s, sizeof(s), "RESET_FLAGS %08lX CLOCK %s\r\n", (unsigned long)reset_cause,
             clock_ok ? "72MHz" : "FAIL");
    serial_send(0, s);
}
void app_step(void) {
    uint32_t now = millis();
    heartbeat = now;
    uint32_t dt = now - loop_at;
    if (dt * 1000 > app.max_loop_us)
        app.max_loop_us = dt * 1000;
    loop_at = now;
    safety_step(now);
    bool storage_idle = !app.moving && !app.left && !app.right &&
                        (app.lid == LID_IDLE || app.lid == LID_COMMIT || app.lid == LID_HELD);
    storage_step(storage_idle);
    if (store_state == STORE_READY && !boot_submitted) {
        Transaction t = {0};
        t.type = TX_BOOT;
        if (storage_begin(&t))
            boot_submitted = true;
    }
    bool ok;
    if (storage_done(&ok)) {
        if (boot_submitted && !boot_complete) {
            boot_complete = ok;
            if (!ok)
                app_message("ERR BOOT STORAGE");
        } else if (app.lid == LID_COMMIT) {
            if (ok) {
                beep(2);
                audio_queue(3, false);
                app.deposit_ok = true;
                app.beam_pulse_valid = true;
                app.beam_pulse_at = now;
                app_message("DEPOSIT +1 COMMITTED");
                app.lid = LID_DELAY;
                lid_at = now;
            } else {
                app.lid = LID_HELD;
                app.hold_reason = HOLD_STORAGE;
                app_message("ERR DEPOSIT STORAGE");
            }
        } else
            app_transaction_result(ok);
    }
    if (elapsed(now, control_at, 10)) {
        control_at = now;
        line_step(now);
        motion_step(now);
    }
    devices_step(app.moving, lid_closed(), app.lid == LID_IDLE, app.mode == MODE_MAINTENANCE);
    rfid_step();
    Uid uid;
    if (rfid_event(&uid))
        app_card(&uid);
    lid_step(millis());
    app.beam_active = beam_blocked;
    if (app.lid == LID_IDLE) {
        if (beam_event != idle_beam_seen) {
            idle_beam_seen = beam_event;
            if (beam_duration >= 30 && beam_duration <= 2000) {
                app.beam_pulse_valid = true;
                app.beam_pulse_at = now;
            }
        } else if (beam_blocked && !idle_beam_was_blocked) {
            app.beam_pulse_valid = true;
            app.beam_pulse_at = now;
        }
    } else {
        idle_beam_seen = beam_event;
    }
    idle_beam_was_blocked = beam_blocked;
    app_ui_step();
    char line[128];
    for (unsigned port = 0; port < 2; port++)
        if (serial_line((uint8_t)port, line, sizeof(line)))
            app_command((uint8_t)port, line);
    if (!app.moving || (!irq_faults && elapsed(now, dev.mcp_at, 50) == false &&
                        ((dev.sensor_off & S_MPU) || elapsed(now, dev.mpu_at, 200) == false)))
        watchdog_feed();
}
bool app_sensor_set(unsigned bit, bool enable) {
    if (bit > 9)
        return false;
    uint16_t mask = (uint16_t)BIT(bit);
    if (enable) {
        dev.sensor_off &= (uint16_t)~mask;
        if (mask == S_RANGE)
            dev.full_unknown = true;
        if (mask == S_MPU)
            dev.mpu_at = millis();
    } else {
        dev.sensor_off |= mask;
        if (mask == S_COLL) {
            app.faults &= ~F_COLLISION;
            clear_irq_bit(F_COLLISION);
        } else if (mask == S_OBS) {
            app.faults &= ~F_OBSTACLE;
        } else if (mask == S_MPU) {
            app.faults &= ~(F_MPU | F_TILT);
            dev.roll10 = dev.pitch10 = 0;
        } else if (mask == S_LINE && app.mode == MODE_LINE) {
            app_stop(0);
        }
    }
    return true;
}
/* Explicit bench-only operations are called by the authenticated console. */
bool app_line_start(unsigned target) {
    if ((dev.sensor_off & S_LINE) || target < 1 || target > 2 || app.moving || !can_move())
        return false;
    app.mode = MODE_LINE;
    app.line_free = false;
    app.line_searching = false;
    app.stations = 0;
    app.target = (uint8_t)target;
    marker_locked = marker_pending = marker_clear = line_lost = false;
    line_mem_dir = 0;
    line_prev_err = line_d_filt = 0;
    line_center_at = millis();
    line_was_straight = false;
    return true;
}
bool app_line_manual_start(void) {
    if ((dev.sensor_off & S_LINE) || app.moving || app.lid != LID_IDLE || !boot_complete ||
        store_state != STORE_READY)
        return false;
    if (conditions() || !clear_irq_faults())
        return false;
    app_stop(0);
    app.faults = 0;
    app.armed = true;
    app.mode = MODE_LINE;
    app.line_free = true;
    app.line_searching = false;
    app.stations = 0;
    app.target = 0;
    if (app.line_pwm < 30 || app.line_pwm > 80)
        app.line_pwm = LINE_DEFAULT_PWM;
    marker_locked = marker_pending = marker_clear = line_lost = false;
    line_mem_dir = 0;
    line_prev_err = line_d_filt = 0;
    line_center_at = millis();
    line_was_straight = false;
    return true;
}
void app_line_manual_stop(void) {
    app_stop(0);
}
bool app_close(void) {
    uint32_t other_faults = (app.faults | irq_faults) & ~(F_LID | F_ESTOP | F_STOP);
    if (app.moving || beam_blocked || !app.armed || !settings.calibrated || other_faults ||
        !dev.mcp || !dev.adc_valid || dev.vbat_mv < 7000)
        return false;
    app.faults &= ~F_LID;
    app.manual_open = false;
    app.hold_reason = HOLD_NONE;
    lid_begin(settings.close_us, LID_CLOSING);
    return true;
}
bool app_servo_test(unsigned pulse) {
    if (!app.armed || app.moving || app.left || app.right || (irq_faults & ~F_ESTOP) ||
        !dev.mcp || !dev.adc_valid || dev.vbat_mv < 7000 || pulse < 900 || pulse > 2100)
        return false;
    if ((!app.servo && pulse != 1500) || (app.servo && abs_i((int)pulse - app.servo) > 20))
        return false;
    app.servo = (uint16_t)pulse;
    servo_output(app.servo);
    app.lid = LID_HELD;
    app.hold_reason = HOLD_SERVO;
    return true;
}
