#ifndef CONFIG_H
#define CONFIG_H
#include <stdint.h>
#include <stdbool.h>
/* Commission every physical input before enabling actuators. */
#define HSE_HZ 8000000u
#if HSE_HZ != 8000000u
#error "Recalculate and update platform.c clock configuration for another crystal"
#endif
#define OLED_ADDR 0x3c
#define OLED_SH1106 0
#define MPU_ADDR 0x68
#define BUZZER_ACTIVE_LOW 0
#define BUZZER_PASSIVE 0
/* Route buzzer beeps to DFPlayer speaker tracks (0008.mp3 / 0009.mp3) when M09 is absent. */
#ifndef BUZZER_USE_SPEAKER
#define BUZZER_USE_SPEAKER 1
#endif
#ifdef BOARD_C1_100
#define BOARD_NAME "C1"
/* C1 drives GPB0..3 through buffers and pulls GPB5/6 down externally. */
#define MCP_GPPUB_INIT 0x10
/* Bench-verified C1 100mm motor wiring (2026-12-23):
   Hardware Ch A (PA8/GPA0-1/J3) drives chassis right wheel (+ forward).
   Hardware Ch B (PA11/GPA2-3/J4) drives chassis left wheel (- forward). */
#define MOTOR_SWAP_LR 1
#define MOTOR_LEFT_INVERT 1
#define MOTOR_RIGHT_INVERT 0
/* Bench-verified C1 3-way tracker: reflective white=0, black tape/air=1. */
#define LINE_ACTIVE_HIGH 1
#define LINE_SWAP_LR 0
/* 5V VM requires >=40% to start unloaded; 50% default for offline floor tuning. */
#define LINE_DEFAULT_PWM 50
/* J23 front obstacle sits at ~1.65V (PB8=0) pending external 4.7k pull-up;
   set back to 1 after J23 pull-up is verified. E-stop & collision stay active. */
#ifndef OBSTACLE_USE_SENSOR
#define OBSTACLE_USE_SENSOR 0
#endif
#else
#define BOARD_NAME "A1"
#define MCP_GPPUB_INIT 0x7f
#define MOTOR_SWAP_LR 0
#define MOTOR_LEFT_INVERT 0
#define MOTOR_RIGHT_INVERT 0
#define LINE_ACTIVE_HIGH 0
#define LINE_SWAP_LR 0
#define LINE_DEFAULT_PWM 25
#ifndef OBSTACLE_USE_SENSOR
#define OBSTACLE_USE_SENSOR 1
#endif
#endif
#define BOOT_PREFIX "BOOT " BOARD_NAME " "
#if BUZZER_USE_SPEAKER
#define FW_VERSION BOARD_NAME "-0.1.0-SPK"
#else
#define FW_VERSION BOARD_NAME "-0.1.0"
#endif
#define AUDIO_TRACK_BEEP_1 8
#define AUDIO_TRACK_BEEP_2 9
#define ENCODER_EDGES 4
#define BEAM_ACTIVE_HIGH 0
#define OBSTACLE_ACTIVE_HIGH 0
#define LID_CLOSED_HIGH 0
/* Lightweight 3D-printed lid cannot hold the J19 spring switch depressed after
   servo_output(0); set to 1 only if a physical closed-lid sensor is mechanically engaged. */
#ifndef LID_USE_SWITCH
#define LID_USE_SWITCH 0
#endif
#define NEAR_ACTIVE_HIGH 0
#define AUDIO_BUSY_HIGH 0
/* Bench DFPlayer BUSY is 3.45V: 20k series / 100k to GND before GPA6. */
#define AUDIO_BUSY_DIVIDER 1
#define LIGHT_DARK_HIGH 1
#define LIGHT_DIGITAL 0
/* Measured VCC/OUT/GND mechanical key modules: idle 0 V, pressed 3.29 V.
   MODE/BACK OUT require external 10k pulldowns. Encoder SW stays active-low. */
#ifndef MODE_KEY_ACTIVE_HIGH
#define MODE_KEY_ACTIVE_HIGH 1
#endif
#ifndef BACK_KEY_ACTIVE_HIGH
#define BACK_KEY_ACTIVE_HIGH 1
#endif
#define ENABLE_WATCHDOG 0
#define ENABLE_TEST_COMMANDS 0
#define USERS_MAX 64
#define POINTS_MAX 999999u
#define BIT(n) (1u << (n))
static inline bool elapsed(uint32_t now, uint32_t then, uint32_t period) {
    return (uint32_t)(now - then) >= period;
}
typedef struct {
    uint8_t len, b[10];
} Uid;
typedef struct {
    uint16_t id;
    Uid uid;
    uint8_t role, status;
    uint32_t points, count;
} User;
enum { USER_ACTIVE = 1, USER_LOST = 2, USER_DELETED = 3 };
enum { ROLE_USER = 0, ROLE_ADMIN = 1 };
enum { TX_REGISTER = 1, TX_STATUS, TX_DEPOSIT, TX_REDEEM, TX_CONFIG, TX_BOOT, TX_ADMIN_RECOVER,
       TX_ROLE };
typedef struct {
    uint16_t close_us, open_us, full_mm, clear_mm, pwm_max, light_on, light_off;
    uint16_t adc_scale;
    int16_t roll_zero, pitch_zero;
    uint8_t calibrated, mute, volume;
} Settings;
enum {
    F_ESTOP = BIT(0),
    F_COLLISION = BIT(1),
    F_TILT = BIT(2),
    F_BATTERY = BIT(3),
    F_LID = BIT(4),
    F_MCP = BIT(5),
    F_MPU = BIT(6),
    F_OBSTACLE = BIT(7),
    F_LINE = BIT(8),
    F_STOP = BIT(9),
    F_COMMAND = BIT(10),
    F_CLOCK = BIT(11),
    F_SCHED = BIT(12),
    F_ADC = BIT(13)
};
enum {
    S_RANGE = BIT(0),
    S_BEAM = BIT(1),
    S_DHT = BIT(2),
    S_LIGHT = BIT(3),
    S_NEAR = BIT(4),
    S_COLL = BIT(5),
    S_OBS = BIT(6),
    S_MPU = BIT(7),
    S_RFID = BIT(8),
    S_LINE = BIT(9)
};
#define SENSOR_OFF_DEFAULT (OBSTACLE_USE_SENSOR ? 0u : S_OBS)
#endif
