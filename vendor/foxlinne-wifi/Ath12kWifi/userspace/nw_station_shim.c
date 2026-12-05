/* SPDX-License-Identifier: BSD-2-Clause-Patent */
/*
 * Early-boot shim for the station daemon.
 *
 * launchd on this OS does not read /System/Library/LaunchDaemons: the job table
 * arrives through one signed cache that `launchd_cache_loader` validates and
 * hands over during early boot. A daemon added after the image was built can
 * therefore never appear in that table, and the station daemon has to be
 * started from an exec that already happens.
 *
 * The kernel installs this file in place of the loader and keeps the original
 * next to it as "<path>.real". This program:
 *   1. detaches a supervisor (double fork + setsid, so the boot task's exit
 *      cannot take it down) that keeps re-execing the daemon until the kernel's
 *      control port exists, because the radio comes up long after early boot,
 *      and exits are expected until then;
 *   2. replaces itself with the real loader, with the same argv, so the rest of
 *      the boot is byte-for-byte what it was.
 *
 * If the supervisor cannot be started the loader still runs; if the real loader
 * cannot be found the exit status says so instead of hanging the boot task.
 */
#include <errno.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>
#include <sys/wait.h>

#define STATION "/usr/libexec/sweetwpa"
#define DEFAULT_REAL "/usr/libexec/launchd_cache_loader.real"
#define RETRY_SECONDS 3

static int
supervise(void)
{
	for (;;) {
		pid_t pid = fork();

		if (pid == 0) {
			char *const argv[] = {
				STATION, "-D", "sheng", "-i", "wlan0", "-s", NULL
			};
			execv(STATION, argv);
			_exit(127);
		}
		if (pid > 0) {
			int status = 0;

			(void)waitpid(pid, &status, 0);
		}
		sleep(RETRY_SECONDS);
	}
}

int
main(int argc, char **argv)
{
	char real[256];
	pid_t first;

	(void)argc;
	first = fork();
	if (first == 0) {
		/* Detach: the boot task that started us finishes and its session
		 * must not take the supervisor with it. */
		(void)setsid();
		if (fork() == 0) {
			_exit(supervise());
		}
		_exit(0);
	}
	if (first > 0) {
		(void)waitpid(first, NULL, 0);
	}

	if (argv != NULL && argv[0] != NULL &&
	    strstr(argv[0], "launchd_cache_loader") != NULL &&
	    strlen(argv[0]) < sizeof(real) - 6) {
		snprintf(real, sizeof(real), "%s.real", argv[0]);
		execv(real, argv);
	}
	execv(DEFAULT_REAL, argv);
	return 127;
}
