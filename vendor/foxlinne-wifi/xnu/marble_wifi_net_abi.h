/* SPDX-License-Identifier: BSD-2-Clause-Patent */
/* Plain-C boundary between MarbleWifiNet (XNU built-in IOKit/BSD) and
 * marble_wifi_runtime.c (embedded Wi-Fi bundle). */
#ifndef MARBLE_WIFI_NET_ABI_H
#define MARBLE_WIFI_NET_ABI_H

#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

#define MARBLE_NW_CONTROL_NAME "org.unixnu.wifi.control"
#define MARBLE_NW_CONTROL_GET_SESSION 1

enum {
	MARBLE_NW_STA_OFF = 0,
	MARBLE_NW_STA_IDLE = 1,
	MARBLE_NW_STA_SCANNING = 2,
	MARBLE_NW_STA_AUTH = 3,
	MARBLE_NW_STA_ASSOC = 4,
	MARBLE_NW_STA_KEYS = 5,
	MARBLE_NW_STA_UP = 6,
};

enum {
	MARBLE_NW_RES_OK = 0,
	MARBLE_NW_RES_NOT_FOUND = 1,
	MARBLE_NW_RES_TIMEOUT = 2,
	MARBLE_NW_RES_REJECTED = 3,
	MARBLE_NW_RES_BAD_KEY = 4,
	MARBLE_NW_RES_UNSUPPORTED = 5,
	MARBLE_NW_RES_FAILED = 6,
};

enum {
	MARBLE_NW_CTL_OK = 0,
	MARBLE_NW_CTL_INVALID = 1,
	MARBLE_NW_CTL_BUSY = 2,
	MARBLE_NW_CTL_NOT_READY = 3,
	MARBLE_NW_CTL_AUTH_FAILED = 4,
	MARBLE_NW_CTL_TIMED_OUT = 5,
	MARBLE_NW_CTL_UNSUPPORTED = 6,
	MARBLE_NW_CTL_NO_MEMORY = 7,
	MARBLE_NW_CTL_NOT_FOUND = 8,
	MARBLE_NW_CTL_DRIVER_FAILED = 9,
	MARBLE_NW_CTL_STALE = 10,
};

enum {
	MARBLE_NW_CTL_SEND_OK = 0,
	MARBLE_NW_CTL_SEND_AGAIN = 1,
	MARBLE_NW_CTL_SEND_CLOSED = 2,
};

struct marble_wifi_bss_info {
	uint8_t bssid[6];
	uint8_t ssid_len;
	uint8_t ssid[32];
	uint32_t freq_mhz;
	int8_t signal_dbm;
	uint16_t caps, beacon_int;
	uint32_t age_ms;
	uint16_t ie_len;
	uint8_t ie[384];
};

struct marble_wifi_status {
	uint32_t state;
	int32_t result;
	uint8_t bssid[6];
	uint8_t ssid_len;
	uint8_t ssid[32];
	uint32_t freq_mhz;
	int8_t signal_dbm;
	uint8_t mac[6];
	uint32_t channels, tx_rate_100kbps;
};

typedef int (*marble_wifi_packet_reader)(void *context, size_t offset, void *destination, size_t length);

struct marble_wifi_events {
	void (*scan_done)(void);
	void (*connect_done)(int result);
	void (*link_lost)(int reason);
	void (*rx)(const uint8_t *eth, size_t len);
	void (*rx_flush)(void);
	void (*rx_packet)(void *context, size_t length, marble_wifi_packet_reader reader);
	void (*link_update)(const struct marble_wifi_status *status);
};

struct marble_wifi_net_ops {
	void (*set_events)(const struct marble_wifi_events *ev);
	int (*scan)(const uint8_t *ssid, size_t len);
	int (*bss_count)(void);
	int (*bss_get)(int i, struct marble_wifi_bss_info *out);
	int (*connect)(const uint8_t *ssid, size_t len, const uint8_t *bssid, const char *pass, size_t plen);
	void (*disconnect)(void);
	void (*power)(int enabled);
	int (*tx_packet)(void *context, size_t length, marble_wifi_packet_reader reader, void (*release)(void *));
	void (*status_get)(struct marble_wifi_status *st);
	void (*wake)(void);
};

struct marble_wifi_ctl_transport {
	void *context;
	int (*send)(void *context, uint64_t session, const void *bytes, size_t length);
	void (*wake)(void *context);
};

struct marble_wifi_ctl_ops {
	int (*transport_set)(const struct marble_wifi_ctl_transport *transport);
	int (*attach)(uint64_t *session);
	void (*detach)(uint64_t session);
	int (*receive)(uint64_t session, size_t length, int (*reader)(void *, void *, size_t), void *context);
	void (*writable)(uint64_t session);
	void (*wake)(void);
};

struct marble_wifi_host_ops {
	int (*ctl_start)(const struct marble_wifi_ctl_ops *ops);
	int (*net_start)(const uint8_t mac[6], const struct marble_wifi_net_ops *ops);
};

#ifdef __cplusplus
}
#endif
#endif
