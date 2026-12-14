/*
 * FocusLock Agent.app main executable.
 *
 * macOS grants Camera / Automation permissions to the "responsible" app bundle. If this
 * bundle's executable were a shell script (or exec'd Python), TCC would attribute the
 * request to bash/python, which have no usage descriptions, and camera access would fail.
 * So this small binary *spawns* the venv's Python as a child: the child inherits this
 * bundle as its responsible process, and the prompts say "FocusLock Agent".
 *
 * AGENT_DIR is baked in at build time (scripts/build_app.sh writes launcher_config.h).
 */
#include <errno.h>
#include <signal.h>
#include <spawn.h>
#include <stdio.h>
#include <sys/wait.h>
#include <unistd.h>

#include "launcher_config.h"

extern char **environ;
static pid_t child = 0;

static void forward(int sig) {
    if (child > 0) kill(child, sig);
}

int main(void) {
    if (chdir(AGENT_DIR) != 0) {
        perror("FocusLock Agent: chdir " AGENT_DIR);
        return 1;
    }
    char *argv[] = {AGENT_DIR "/.venv/bin/python", "-m", "focuslock_agent", "run", NULL};
    signal(SIGTERM, forward);
    signal(SIGINT, forward);
    signal(SIGHUP, forward);

    int rc = posix_spawn(&child, argv[0], NULL, NULL, argv, environ);
    if (rc != 0) {
        fprintf(stderr, "FocusLock Agent: cannot start %s (error %d). Run `uv sync` in %s.\n",
                argv[0], rc, AGENT_DIR);
        return 1;
    }
    int status = 0;
    while (waitpid(child, &status, 0) < 0) {
        if (errno != EINTR) return 1;
    }
    return WIFEXITED(status) ? WEXITSTATUS(status) : 1;
}
