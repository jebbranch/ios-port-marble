#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#include "marble_modem_mp_assign.h"

static unsigned checks;
#define CHECK(condition) do { ++checks; assert(condition); } while (0)

static int
call_equal(const marble_mp_assign_call_t *a, const marble_mp_assign_call_t *b)
{
	return a->fnid == b->fnid && a->arginfo == b->arginfo &&
	    a->x2 == b->x2 && a->x3 == b->x3 && a->x4 == b->x4 &&
	    a->x5 == b->x5 && a->shared_pa == b->shared_pa &&
	    a->shared_bytes == b->shared_bytes && a->args_pa == b->args_pa &&
	    a->source_bytes == b->source_bytes &&
	    a->destination_bytes == b->destination_bytes;
}

static uint32_t
le32(const uint8_t *p)
{
	return (uint32_t)p[0] | ((uint32_t)p[1] << 8) |
	    ((uint32_t)p[2] << 16) | ((uint32_t)p[3] << 24);
}

static uint64_t
le64(const uint8_t *p)
{
	return (uint64_t)le32(p) | ((uint64_t)le32(p + 4) << 32);
}

int
main(void)
{
	struct guarded_buffer {
		uint8_t bytes[MARBLE_MP_ASSIGN_ARGS_BYTES];
		uint8_t guard[16];
	} guarded;
	uint8_t original[MARBLE_MP_ASSIGN_ARGS_BYTES];
	marble_mp_assign_call_t call, decoded, saved_call;
	const uint64_t low = 0xa8e10000ull;

	memset(&guarded, 0xa5, sizeof(guarded));
	memset(&call, 0x3c, sizeof(call));
	CHECK(marble_mp_assign_build(guarded.bytes, sizeof(guarded.bytes),
	    low, &call) == MARBLE_MP_ASSIGN_OK);
	CHECK(call.fnid == 0x42000c16ull && call.arginfo == 0x1117u);
	CHECK(call.x2 == low + 0x4040 && call.x3 == 16);
	CHECK(call.x4 == low + 0x4000 && call.x5 == low + 0x40c0);
	CHECK(call.shared_pa == low + 0x10000 && call.shared_bytes == 0x280000);
	CHECK(call.source_bytes == 4 && call.destination_bytes == 48);
	CHECK(le32(guarded.bytes + 0x00) == 3);
	CHECK(le64(guarded.bytes + 0x40) == low + 0x10000);
	CHECK(le64(guarded.bytes + 0x48) == 0x280000);
	CHECK(le32(guarded.bytes + 0x80) == 3 && le32(guarded.bytes + 0x84) == 6);
	CHECK(le32(guarded.bytes + 0x98) == 15 && le32(guarded.bytes + 0x9c) == 6);
	CHECK(le64(guarded.bytes + 0xc0) == 4);
	CHECK(le64(guarded.bytes + 0xc8) == low + 0x4080);
	CHECK(le64(guarded.bytes + 0xd0) == 48 && le64(guarded.bytes + 0xd8) == 0);
	CHECK(le64(guarded.bytes + 0xe0) == 0 && le64(guarded.bytes + 0xf8) == 0);
	for (unsigned i = 4; i < 0x40; ++i) CHECK(guarded.bytes[i] == 0);
	for (unsigned i = 0x50; i < 0x80; ++i) CHECK(guarded.bytes[i] == 0);
	for (unsigned i = 0xa0; i < 0xc0; ++i) CHECK(guarded.bytes[i] == 0);
	for (unsigned i = 0xe0; i < sizeof(guarded.bytes); ++i)
		CHECK(guarded.bytes[i] == 0);
	for (unsigned i = 0; i < sizeof(guarded.guard); ++i)
		CHECK(guarded.guard[i] == 0xa5);
	memcpy(original, guarded.bytes, sizeof(original));

	memset(&decoded, 0x69, sizeof(decoded));
	CHECK(marble_mp_assign_validate(guarded.bytes, sizeof(guarded.bytes),
	    low, &decoded) == MARBLE_MP_ASSIGN_OK);
	CHECK(call_equal(&call, &decoded));

	/* Every byte, including reserved padding, must be authenticated by the
	 * host-side validator before the caller is allowed to issue the SMC. */
	for (unsigned i = 0; i < sizeof(guarded.bytes); ++i) {
		guarded.bytes[i] ^= 0x5a;
		memset(&decoded, 0x96, sizeof(decoded));
		saved_call = decoded;
		CHECK(marble_mp_assign_validate(guarded.bytes, sizeof(guarded.bytes),
		    low, &decoded) == MARBLE_MP_ASSIGN_FORMAT);
		CHECK(call_equal(&saved_call, &decoded));
		guarded.bytes[i] ^= 0x5a;
	}
	CHECK(memcmp(guarded.bytes, original, sizeof(original)) == 0);

	/* Invalid calls leave both outputs unchanged. */
	memset(&call, 0x71, sizeof(call));
	saved_call = call;
	CHECK(marble_mp_assign_build(guarded.bytes, sizeof(guarded.bytes) - 1,
	    low, &call) == MARBLE_MP_ASSIGN_ARGUMENT);
	CHECK(call_equal(&saved_call, &call));
	CHECK(memcmp(guarded.bytes, original, sizeof(original)) == 0);
	CHECK(marble_mp_assign_build(guarded.bytes, sizeof(guarded.bytes),
	    0xa7ffff000ull, &call) == MARBLE_MP_ASSIGN_RANGE);
	CHECK(call_equal(&saved_call, &call));
	CHECK(memcmp(guarded.bytes, original, sizeof(original)) == 0);
	CHECK(marble_mp_assign_validate(guarded.bytes, sizeof(guarded.bytes) - 1,
	    low, &call) == MARBLE_MP_ASSIGN_ARGUMENT);
	CHECK(call_equal(&saved_call, &call));

	CHECK(marble_mp_assign_build(guarded.bytes, sizeof(guarded.bytes),
	    0xa8000000ull, &call) == MARBLE_MP_ASSIGN_OK);
	CHECK(marble_mp_assign_build(guarded.bytes, sizeof(guarded.bytes),
	    0xb6000000ull - 0x290000ull, &call) == MARBLE_MP_ASSIGN_OK);
	CHECK(marble_mp_assign_build(guarded.bytes, sizeof(guarded.bytes),
	    0xb6000000ull - 0x290000ull + 0x10000, &call) == MARBLE_MP_ASSIGN_RANGE);
	CHECK(marble_mp_assign_build(guarded.bytes, sizeof(guarded.bytes),
	    low + 1, &call) == MARBLE_MP_ASSIGN_RANGE);

	/* Prevent a call structure from aliasing the bytes it describes. */
	CHECK(marble_mp_assign_build(guarded.bytes, sizeof(guarded.bytes), low,
	    (marble_mp_assign_call_t *)(void *)guarded.bytes) ==
	    MARBLE_MP_ASSIGN_ARGUMENT);

	printf("PASS: MP_ASSIGN ABI blocks, bounds, output preservation and all-byte mutation rejection (%u checks)\n",
	    checks);
	return 0;
}
