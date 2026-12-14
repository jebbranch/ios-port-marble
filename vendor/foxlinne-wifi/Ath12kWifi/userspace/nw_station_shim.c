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
 *
 * The supervisor also owns the daemon's configuration. The kernel writes one
 * too, but a config the daemon cannot open only surfaces as "failed to read or
 * parse configuration" with no reason at all, so this checks the file, repairs
 * it from the copy below when it is missing or empty, and says what it found.
 */
#include <errno.h>
#include <fcntl.h>
#include <spawn.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <sys/stat.h>
#include <sys/wait.h>

#define STATION "/usr/libexec/sweetwpa"
#define CONFIG "/usr/libexec/sweetwpa.conf"
#define CONFIG_TMP "/tmp/sweetwpa.conf"
#define SELF "/usr/libexec/launchd_cache_loader"
#define PROBE "/usr/libexec/marblemetalprobe"
#define DEFAULT_REAL SELF ".real"
#define SUPERVISE_ARG "--supervise"
#define RETRY_SECONDS 3

extern char **environ;

#ifndef MARBLE_METAL_PROBE_ONLY
/* Only settings this build compiled in: the frontend adds the network itself,
 * and update_config does not exist here (CONFIG_NO_CONFIG_WRITE). */
static const char config_text[] =
	"# Network management is done by the control frontend.\n"
	"ap_scan=1\n";

static int
config_readable(const char *path)
{
	char buf[64];
	int fd;
	ssize_t got;
	int saved;

	fd = open(path, O_RDONLY);
	if (fd < 0) {
		saved = errno;
		printf("MARBLE SHIM: config %s open errno=%d\n", path, saved);
		return 0;
	}
	got = read(fd, buf, sizeof(buf));
	saved = errno;
	close(fd);
	if (got <= 0) {
		printf("MARBLE SHIM: config %s empty (%d errno=%d)\n", path,
		    (int)got, got < 0 ? saved : 0);
		return 0;
	}
	printf("MARBLE SHIM: config %s ok bytes=%d\n", path, (int)got);
	return 1;
}

static int
config_write(const char *path)
{
	int fd;
	ssize_t put;

	fd = open(path, O_WRONLY | O_CREAT | O_TRUNC, 0644);
	if (fd < 0) {
		printf("MARBLE SHIM: config %s create errno=%d\n", path, errno);
		return 0;
	}
	put = write(fd, config_text, sizeof(config_text) - 1);
	printf("MARBLE SHIM: config %s wrote=%d errno=%d\n", path, (int)put,
	    put < 0 ? errno : 0);
	close(fd);
	return put == (ssize_t)(sizeof(config_text) - 1) &&
	    config_readable(path);
}

/* Returns the path the daemon should be given. The copy in this binary is
 * written every time: the kernel writes one too, but the daemon rejects the
 * whole file on a single unknown field, and only this side can be sure the
 * contents match the build. */
static const char *
ensure_config(void)
{
	if (config_write(CONFIG)) {
		printf("MARBLE SHIM: config %s written\n", CONFIG);
		return CONFIG;
	}
	if (config_readable(CONFIG)) {
		printf("MARBLE SHIM: config %s kept\n", CONFIG);
		return CONFIG;
	}
	/* /usr/libexec can be unwritable while the root is still settling. */
	if ((mkdir("/tmp", 01777) == 0 || errno == EEXIST) &&
	    config_write(CONFIG_TMP)) {
		printf("MARBLE SHIM: config using %s\n", CONFIG_TMP);
		return CONFIG_TMP;
	}
	printf("MARBLE SHIM: no usable config, the daemon will refuse to start\n");
	return CONFIG;
}
#endif

static int
supervise(void)
{
	/* A console is not a terminal, so stdout would otherwise stay buffered
	 * and this process never exits: every line here has to be unbuffered. */
	(void)setvbuf(stdout, NULL, _IONBF, 0);

#ifdef MARBLE_METAL_PROBE_ONLY
	printf("MARBLE SHIM: native Metal probe only\n");
#else
	const char *config = ensure_config();
	printf("MARBLE SHIM: supervisor uid=%d config=%s\n", (int)getuid(),
	    config);
#endif
	(void)setsid();

	/* One-shot before the supervisor loop: ask Metal for a device, which is
	 * the only thing that runs its accelerator discovery (plugin bundle
	 * load, then -initWithAcceleratorPort:).  A missing or failing probe
	 * cannot affect the loop below - the child just exits. */
	{
		struct stat st;
		pid_t probe;

		if (stat(PROBE, &st) == 0) {
			printf("MARBLE SHIM: probe %s %lld bytes mode=%o\n", PROBE,
			    (long long)st.st_size, (unsigned)(st.st_mode & 07777));
		} else {
			printf("MARBLE SHIM: probe %s missing (errno %d)\n", PROBE,
			    errno);
		}

		probe = fork();
		if (probe == 0) {
			char *const argv[] = { PROBE, NULL };
			execv(PROBE, argv);
			printf("MARBLE SHIM: probe exec %s failed errno=%d\n", PROBE,
			    errno);
			_exit(127);
		}
		if (probe > 0) {
			int probe_status = 0;

			(void)waitpid(probe, &probe_status, 0);
			printf("MARBLE SHIM: probe finished status=%#x\n",
			    (unsigned)probe_status);
		}
	}

#ifdef MARBLE_METAL_PROBE_ONLY
	return 0;
#else
	for (;;) {
		pid_t pid = fork();

		if (pid == 0) {
			char *const argv[] = {
				/* -y makes the daemon name the file it cannot
				 * open, which is the only way to tell a missing
				 * file from an unreadable one. */
				/* en0 is the port's net device; the driver
				 * refuses anything else when it initialises. */
				STATION, "-D", "sheng", "-i", "en0", "-d", "-y",
				"-c", (char *)config, NULL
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
#endif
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
