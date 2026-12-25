#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include "marble_modem_active.h"

enum { SMEM_BYTES=0x20000, PART_OFFSET=0x100, PART_BYTES=0x1ee00, TOC_OFFSET=SMEM_BYTES-0x1000 };
static union { uint32_t align; uint8_t bytes[SMEM_BYTES]; } backing;
static int lock_calls, unlock_calls, ring_calls, lock_fail, ring_fail;
static uint32_t last_ring;

static void put32(uint32_t o, uint32_t v) { assert(!(o&3) && o<SMEM_BYTES-3); memcpy(backing.bytes+o,&v,4); }
static uint32_t get32(uint32_t o) { uint32_t v; memcpy(&v,backing.bytes+o,4); return v; }
static void fixture(void) {
  memset(&backing,0,sizeof(backing)); lock_calls=unlock_calls=ring_calls=0; lock_fail=ring_fail=0; last_ring=0;
  put32(TOC_OFFSET,0x434f5424u); put32(TOC_OFFSET+4,1); put32(TOC_OFFSET+8,1);
  put32(TOC_OFFSET+32,PART_OFFSET); put32(TOC_OFFSET+36,PART_BYTES);
  put32(TOC_OFFSET+44,0u | (1u<<16)); put32(TOC_OFFSET+48,32);
  put32(PART_OFFSET,0x54525024u); put32(PART_OFFSET+4,0u | (1u<<16));
  put32(PART_OFFSET+8,PART_BYTES); put32(PART_OFFSET+12,32); put32(PART_OFFSET+16,PART_BYTES);
}
static int lock_cb(void *ctx) { (void)ctx; lock_calls++; return lock_fail ? -1 : 0; }
static void unlock_cb(void *ctx) { (void)ctx; unlock_calls++; }
static int ring_cb(void *ctx, uint32_t id) { (void)ctx; ring_calls++; last_ring=id; return ring_fail ? -9 : 0; }
static void check_item(uint32_t off) {
  assert(get32(off)==MARBLE_SMP2P_MAGIC); assert(get32(off+4)==0x101u); assert(get32(off+8)==(0u | (1u<<16)));
  assert(get32(off+12)==(16u | (1u<<16))); assert(!memcmp(backing.bytes+off+20,"master-kernel",13));
}
int main(void) {
  marble_smem_t smem; marble_modem_active_io_t io={lock_cb,unlock_cb,ring_cb,NULL}; marble_modem_active_result_t r;
  fixture(); smem=(marble_smem_t){backing.bytes,SMEM_BYTES};
  printf("first rc=%d\n",marble_modem_active_prepare(&smem,&io,&r)); fflush(stdout); assert(r.rc==0); assert(r.rc==0 && !r.out_existed && r.entry_index==0);
  assert(lock_calls==1 && unlock_calls==1 && ring_calls==1 && last_ring==MARBLE_MODEM_ACTIVE_IPCC_ID); check_item(r.out_offset);
  assert(r.out_size==MARBLE_SMP2P_ITEM_BYTES);

  fixture(); lock_fail=1; assert(marble_modem_active_prepare(&smem,&io,&r)==MARBLE_MODEM_ACTIVE_LOCK); assert(lock_calls==1 && !ring_calls);
  fixture(); ring_fail=1; assert(marble_modem_active_prepare(&smem,&io,&r)==MARBLE_MODEM_ACTIVE_RING); assert(r.out_offset && ring_calls==1); check_item(r.out_offset);
  fixture(); put32(PART_OFFSET+12,32+16+340); put32(PART_OFFSET+32,0xa5a5u | (428u<<16)); put32(PART_OFFSET+36,340); put32(PART_OFFSET+40,0); put32(PART_OFFSET+44,0);
  assert(marble_modem_active_prepare(&smem,&io,&r)==0); assert(r.out_existed); check_item(r.out_offset);
  puts("PASS: active SMP2P allocation, master-kernel publish, ring and failure paths"); return 0;
}
