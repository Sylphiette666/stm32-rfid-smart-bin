#ifndef APP_H
#define APP_H
#include "config.h"
enum { MODE_DEPOSIT, MODE_QUERY, MODE_MANUAL, MODE_LINE, MODE_CONVENIENCE, MODE_MAINTENANCE };
enum { LID_IDLE, LID_OPENING, LID_WAIT, LID_BLOCK, LID_COMMIT, LID_DELAY, LID_CLOSING, LID_HELD };
enum { HOLD_NONE, HOLD_BEAM, HOLD_FAULT, HOLD_STORAGE, HOLD_SERVO };
typedef struct {
    uint32_t faults;
    uint8_t mode, lid, hold_reason;
    bool armed, moving;
    int16_t left, right;
    uint16_t servo;
    uint16_t selected, session_user, deposit_armed_user;
    uint8_t stations, target, line_pwm;
    bool line_free, line_swap, line_searching;
    uint32_t max_loop_us;
    /* Read-only activity telemetry for Chinese OLED UI. */
    uint32_t session_at, deposit_armed_at, beam_pulse_at, lid_closed_event_at;
    bool convenience, manual_open, deposit_armed, deposit_ok, deposit_timeout;
    bool beam_active, beam_pulse_valid, lid_closed_event;
    bool near_event, near_rejected;
} App;
extern App app;
void app_init(void);
void app_step(void);
void app_stop(uint32_t fault);
bool app_clear(void);
bool app_arm(void);
bool app_motion(int left, int right);
bool app_line_manual_start(void);
void app_line_manual_stop(void);
uint8_t app_line_sensors(void);
bool app_open(uint16_t id, bool convenience);
bool app_manual_open(void);
bool app_arm_deposit(uint16_t id);
void app_cancel_deposit_arm(void);
bool app_sensor_set(unsigned bit, bool enable);
void app_command(uint8_t port, char *line);
void app_card(const Uid *uid);
void app_message(const char *s);
void serial_notify(const char *s);
void app_notice(const char *s);
void app_ui_init(void);
void app_confirm(void);
void app_back(void);
void app_ui_step(void);
void app_transaction_result(bool ok);
bool app_admin(void);
void app_admin_touch(void);
extern bool local_setup;
#endif
