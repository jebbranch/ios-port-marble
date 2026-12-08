// SPDX-License-Identifier: MIT
/*
 * The bridge, when this build did not link it.
 *
 * Same three entry points as marble_bridge.c, so the plugin compiles and loads
 * either way and says plainly which one it is.  Linking the real library into a
 * bundle whose undefined symbols the linker refuses to defer is not worth the
 * flags: one extra source file keeps both builds honest.
 */
#include <stddef.h>
#include <stdio.h>

int
marble_bridge_open(char *error, size_t error_size)
{
	if (error && error_size) {
		snprintf(error, error_size, "bridge not linked");
	}
	return 0;
}

int
marble_bridge_linked(void)
{
	return 0;
}

/* Same packing as the real bridge: three ASCII characters of the reason. */
unsigned
marble_bridge_error_tag(const char *text)
{
	unsigned a = 0, b = 0, c = 0;

	if (text && text[0]) {
		a = (unsigned char)text[0];
		if (text[1]) {
			b = (unsigned char)text[1];
			if (text[2]) {
				c = (unsigned char)text[2];
			}
		}
	}
	return (a << 16) | (b << 8) | c;
}
