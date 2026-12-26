/*
 * Full-system lifecycle test (run with --tdx --lifecycle).
 *
 *   tdx_guest_test <private physical base>
 *
 * Maps the reserved private range through /dev/mem (needs root and a kernel
 * with CONFIG_STRICT_DEVMEM=n), then: enters the TD, touches the pages
 * (accept), converts one page to shared and back, makes a hypercall, exits.
 */
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/mman.h>
#include <unistd.h>

#include "tdx_ops.h"

#define PAGE 4096UL
#define PAGES 16UL

int
main(int argc, char **argv)
{
    if (argc != 2) {
        fprintf(stderr, "usage: %s <private physical base>\n", argv[0]);
        return 1;
    }
    const uint64_t base = strtoull(argv[1], NULL, 0);
    int fd = open("/dev/mem", O_RDWR | O_SYNC);
    if (fd < 0) {
        perror("/dev/mem");
        return 1;
    }
    volatile uint8_t *p = mmap(NULL, PAGES * PAGE, PROT_READ | PROT_WRITE,
                               MAP_SHARED, fd, (off_t)base);
    close(fd);
    if (p == MAP_FAILED) {
        perror("mmap");
        return 1;
    }

    tdx_enter();
    uint64_t sum = 0;
    for (uint64_t i = 0; i < PAGES; i++) {
        p[i * PAGE] = (uint8_t)(i + 1);
        sum += p[i * PAGE];
    }
    tdx_map_gpa((void *)p, PAGE, 1);
    p[0] = 42;                          /* shared access */
    tdx_map_gpa((void *)p, PAGE, 0);    /* re-accepted on next touch */
    p[0] = 1;
    tdx_vmcall(0);
    tdx_exit();

    printf("TDX lifecycle complete, sum=%llu (expect 136)\n",
           (unsigned long long)sum);
    munmap((void *)p, PAGES * PAGE);
    return sum == 136 ? 0 : 2;
}
