#ifndef DEVICES_H
#define DEVICES_H
#include "config.h"
enum { LIGHT_AUTO, LIGHT_MANUAL_ON, LIGHT_MANUAL_OFF };
typedef struct {
    bool mcp, mpu, oled, rfid, nor, adc_valid, dht_valid, range_valid, full, full_unknown, light;
    bool audio_failed;
    uint8_t light_mode;
    uint8_t mcp_a, mcp_b;
    uint16_t vbat_mv, light_raw, range_mm;
    int16_t roll10, pitch10, temp10;
    uint16_t humidity10;
    uint32_t mcp_at, mpu_at, adc_at, dht_at, range_at;
    uint32_t jedec;
    uint8_t rfid_version;
    uint16_t sensor_off;
} Devices;
extern Devices dev;
void devices_init(void);
void devices_step(bool moving, bool lid_closed, bool idle, bool maintenance);
bool mcp_update(uint8_t mask, uint8_t value);
bool mcp_direction(uint8_t value);
bool devices_light_set(uint8_t mode);
bool devices_light_toggle(void);
#define OLED_ROW_BYTES 48
void display_text(uint8_t row, const char *text);
void display_splash(uint8_t page);
void display_panel(const char rows[8][OLED_ROW_BYTES], uint32_t page);
void display_step(void);
void beep(uint8_t count);
#if BUZZER_USE_SPEAKER
bool speaker_test(uint8_t count);
#endif
void audio_queue(uint8_t track, bool priority);
/* -1 restores the committed setting; 0..100 previews without writing NOR. */
void audio_volume_preview(int volume);
void rfid_init(void);
void rfid_step(void);
bool rfid_event(Uid *uid);
bool rfid_card_test(bool write, const uint8_t data[16]);
bool nor_init(void);
bool nor_read(uint32_t addr, void *data, uint16_t len);
bool nor_program(uint32_t addr, const void *data, uint16_t len);
bool nor_erase(uint32_t addr);
int nor_poll(void); /* 0 busy, 1 done, -1 error */
extern uint32_t nor_capacity;
#endif
