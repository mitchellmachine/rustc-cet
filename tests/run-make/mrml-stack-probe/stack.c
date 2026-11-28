#define _GNU_SOURCE
#include <pthread.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <unistd.h>

extern void mrml_frame_fit(void);
extern void mrml_frame_overflow(void);

static uintptr_t guard_start;
static uintptr_t guard_end;

static void fault(int signal, siginfo_t *info, void *context) {
    (void)context;
    uintptr_t address = (uintptr_t)info->si_addr;
    if (signal == SIGSEGV && info->si_code == SEGV_ACCERR &&
        address >= guard_start && address < guard_end) {
        static const char message[] = "stack probe faulted on the protected guard page\n";
        (void)write(STDOUT_FILENO, message, sizeof(message) - 1);
        _exit(73);
    }
    _exit(74);
}

static void *worker(void *frame) {
    char *storage = malloc(SIGSTKSZ);
    if (storage == NULL)
        abort();
    stack_t alternate = {.ss_sp = storage, .ss_size = SIGSTKSZ};
    if (sigaltstack(&alternate, NULL) != 0)
        abort();
    if (strcmp(frame, "fit") == 0)
        mrml_frame_fit();
    else
        mrml_frame_overflow();
    alternate.ss_flags = SS_DISABLE;
    if (sigaltstack(&alternate, NULL) != 0)
        abort();
    free(storage);
    return NULL;
}

int main(int argc, char **argv) {
    if (argc != 2 || (strcmp(argv[1], "fit") != 0 && strcmp(argv[1], "guard") != 0))
        return 2;
    size_t usable = 128 * 1024;
    long page_size = sysconf(_SC_PAGESIZE);
    if (page_size != 4096)
        return 3;
    char *mapping = mmap(NULL, page_size + usable, PROT_NONE,
                         MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
    if (mapping == MAP_FAILED || mprotect(mapping + page_size, usable, PROT_READ | PROT_WRITE))
        return 4;

    guard_start = (uintptr_t)mapping;
    guard_end = guard_start + page_size;
    struct sigaction action = {.sa_sigaction = fault, .sa_flags = SA_SIGINFO | SA_ONSTACK};
    if (sigemptyset(&action.sa_mask) || sigaction(SIGSEGV, &action, NULL))
        return 5;

    pthread_attr_t attributes;
    pthread_t thread;
    if (pthread_attr_init(&attributes) ||
        pthread_attr_setstack(&attributes, mapping + page_size, usable) ||
        pthread_create(&thread, &attributes, worker, argv[1]) ||
        pthread_attr_destroy(&attributes) || pthread_join(thread, NULL) ||
        munmap(mapping, page_size + usable))
        return 6;
    if (strcmp(argv[1], "fit") != 0)
        return 7;
    puts("small Rust frame returned");
    return 0;
}
