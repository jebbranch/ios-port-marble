/* SPDX-License-Identifier: BSD-2-Clause-Patent */
/*
 * Early-boot shim for the station daemon.
 *
 * launchd on this OS does not read /System/Library/LaunchDaemons: its job table
 * arrives through one signed cache that `launchd_cache_loader` validates and
 * hands over during early boot. The kernel installs this file in place of that
 * loader (keeping the original as "<path>.real"), because the loader is the one
 * exec that already happens before any daemon could be started.
 *
 * Order matters. This program must not fork before it execs the loader: the
 * loader aborts with "launchd port not valid" when the boot task has forked
 * first, so the supervisor is started with posix_spawn (a new task, not a copy
 * of ours) and the loader then runs in this very process, with the same argv.
 *
 * Started with --supervise the same binary is the supervisor: it detaches from
 * the session and keeps re-execing the daemon until the kernel control port
 * exists, because the radio comes up long after early boot and exits until then
 * are expected.
 */
#include <fcntl.h>
#include <spawn.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <sys/wait.h>

#define STATION "/usr/libexec/sweetwpa"
#define CONFIG "/usr/libexec/sweetwpa.conf"
#define SELF "/usr/libexec/launchd_cache_loader"
#define DEFAULT_REAL SELF ".real"
#define SUPERVISE_ARG "--supervise"
#define RETRY_SECONDS 3

extern char **environ;

static int
supervise(void)
{
	(void)setsid();
	for (;;) {
		pid_t pid = fork();

		if (pid == 0) {
			char *const argv[] = {
				STATION, "-D", "sheng", "-i", "wlan0", "-d",
				"-c", CONFIG, NULL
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

/* The supervisor keeps its stdin quiet but sends the daemon's output to the
 * console, which is the only stream this machine records: without it a daemon
 * that exits immediately leaves no trace at all. */
static void
spawn_supervisor(void)
{
	posix_spawn_file_actions_t actions;
	char *const child[] = { (char *)SELF, (char *)SUPERVISE_ARG, NULL };
	pid_t pid = 0;

	if (posix_spawn_file_actions_init(&actions) != 0) {
		return;
	}
	(void)posix_spawn_file_actions_addopen(&actions, 0, "/dev/null",
	    O_RDWR, 0);
	(void)posix_spawn_file_actions_addopen(&actions, 1, "/dev/console",
	    O_WRONLY, 0);
	(void)posix_spawn_file_actions_addopen(&actions, 2, "/dev/console",
	    O_WRONLY, 0);
	(void)posix_spawn(&pid, SELF, &actions, NULL, child, environ);
	posix_spawn_file_actions_destroy(&actions);
}

int
main(int argc, char **argv)
{
	char real[256];

	if (argc > 1 && strcmp(argv[1], SUPERVISE_ARG) == 0) {
		return supervise();
	}
	spawn_supervisor();

	if (argv != NULL && argv[0] != NULL &&
	    strstr(argv[0], "launchd_cache_loader") != NULL &&
	    strlen(argv[0]) < sizeof(real) - 6) {
		snprintf(real, sizeof(real), "%s.real", argv[0]);
		execv(real, argv);
	}
	execv(DEFAULT_REAL, argv);
	return 127;
}
