#ifndef MARBLE_WIFI_DMA_PLAN_H
#define MARBLE_WIFI_DMA_PLAN_H

#include <stdint.h>

#define MARBLE_WIFI_DMA_SID 0x1c01u
#define MARBLE_WIFI_DMA_IOVA 0xa0000000u
#define MARBLE_WIFI_DMA_BLOCK 0x200000u
#define MARBLE_WIFI_DMA_BLOCKS 64u
#define MARBLE_WIFI_DMA_BYTES (MARBLE_WIFI_DMA_BLOCK * MARBLE_WIFI_DMA_BLOCKS)
#define MARBLE_WIFI_DMA_TABLE_WORDS 512u

/* Pure planning over a snapshot: no reads of unknown context registers,
 * no permission changes, and no endpoint bus-master enable. */
struct marble_wifi_smmu_group {
	uint32_t smr;
	uint32_t s2cr;
};

enum marble_wifi_dma_conflict_reason {
	MARBLE_WIFI_DMA_CONFLICT_NONE = 0,
	MARBLE_WIFI_DMA_CONFLICT_SID = 1u << 0,
	MARBLE_WIFI_DMA_CONFLICT_BANK = 1u << 1,
};

/* Exact snapshot entry that blocked a route; this is diagnostic data only. */
struct marble_wifi_dma_conflict {
	unsigned reason;
	unsigned slot;
	uint32_t smr;
	uint32_t s2cr;
};

struct marble_wifi_dma_route {
	unsigned slot;
	unsigned bank;
	uint32_t context_offset;
	uint32_t smr;
	uint32_t s2cr;
};

/* The caller supplies a bank it can actually access. An unused bank is
 * not necessarily writable from the Android bootloader's handoff state. */
int marble_wifi_dma_plan_route(uint32_t id0, uint32_t id1, uint32_t scr0,
    const struct marble_wifi_smmu_group *, unsigned group_count,
    unsigned bank, uint32_t sctlr, struct marble_wifi_dma_route *,
    struct marble_wifi_dma_conflict *);

/* Construct 4K-granule S1 tables for the fixed IOVA and 128 MiB arena.
 * The CPU and endpoint's cache attributes are a board-adapter decision. */
int marble_wifi_dma_build_tables(uint64_t l1[MARBLE_WIFI_DMA_TABLE_WORDS],
    uint64_t l2[MARBLE_WIFI_DMA_TABLE_WORDS], uint64_t l1_pa, uint64_t l2_pa,
    uint64_t arena_pa, unsigned output_bits);

#endif
