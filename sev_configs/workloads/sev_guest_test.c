/*
 * Drive the gem5 AMD SEV/SEV-ES/SEV-SNP model with x86 m5 pseudo-ops.
 *
 * This is an architectural test, not a cryptographic SEV application. With a
 * private physical base argument it assigns, validates, accesses, and removes
 * RMP entries. /dev/mem access requires root and CONFIG_STRICT_DEVMEM=n.
 */

#include <errno.h>
#include <fcntl.h>
#include <inttypes.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/mman.h>
#include <unistd.h>

#define M5OP_SEV_ACTIVATE 0x72
#define M5OP_SEV_DEACTIVATE 0x73
#define M5OP_SNP_RMPUPDATE 0x74
#define M5OP_SNP_PVALIDATE 0x75
#define M5OP_SNP_RMPREMOVE 0x76

#define SEV_FLAG_ES (1ULL << 0)
#define SEV_FLAG_SNP (1ULL << 1)

#define RMP_ATTR_ASID(value) ((uint64_t)(value))
#define RMP_ATTR_PAGE_TYPE(value) ((uint64_t)(value) << 32)
#define RMP_ATTR_VALIDATED (1ULL << 40)
#define RMP_ATTR_IMMUTABLE (1ULL << 41)
#define RMP_ATTR_WRITABLE (1ULL << 42)

#define PAGE_SIZE_4K 4096UL
#define TEST_PAGES 16UL
#define TEST_SIZE (TEST_PAGES * PAGE_SIZE_4K)

static inline void
m5_sev_activate(uint64_t asid, uint64_t vmsa_gpa, uint64_t flags)
{
    __asm__ __volatile__(
        ".byte 0x0f, 0x04; .word %c[op]"
        :
        : "D"(asid), "S"(vmsa_gpa), "d"(flags),
          [op] "i"(M5OP_SEV_ACTIVATE)
        : "memory");
}

static inline void
m5_sev_deactivate(void)
{
    __asm__ __volatile__(
        ".byte 0x0f, 0x04; .word %c[op]"
        :
        : [op] "i"(M5OP_SEV_DEACTIVATE)
        : "memory");
}

static inline uint64_t
m5_snp_rmpupdate(uint64_t spa, uint64_t gpa, uint64_t attributes)
{
    uint64_t result;
    __asm__ __volatile__(
        ".byte 0x0f, 0x04; .word %c[op]"
        : "=a"(result)
        : "D"(spa), "S"(gpa), "d"(attributes),
          [op] "i"(M5OP_SNP_RMPUPDATE)
        : "memory");
    return result;
}

static inline uint64_t
m5_snp_pvalidate(uint64_t spa, uint64_t gpa, uint64_t validate)
{
    uint64_t result;
    __asm__ __volatile__(
        ".byte 0x0f, 0x04; .word %c[op]"
        : "=a"(result)
        : "D"(spa), "S"(gpa), "d"(validate),
          [op] "i"(M5OP_SNP_PVALIDATE)
        : "memory");
    return result;
}

static inline uint64_t
m5_snp_rmpremove(uint64_t spa, uint64_t asid)
{
    uint64_t result;
    __asm__ __volatile__(
        ".byte 0x0f, 0x04; .word %c[op]"
        : "=a"(result)
        : "D"(spa), "S"(asid), [op] "i"(M5OP_SNP_RMPREMOVE)
        : "memory");
    return result;
}

static void *
map_private_memory(uint64_t base)
{
    int fd = open("/dev/mem", O_RDWR | O_SYNC);
    if (fd < 0) {
        perror("open /dev/mem");
        return NULL;
    }

    void *mapping = mmap(
        NULL, TEST_SIZE, PROT_READ | PROT_WRITE, MAP_SHARED, fd, (off_t)base);
    int saved_errno = errno;
    close(fd);
    errno = saved_errno;
    if (mapping == MAP_FAILED) {
        perror("mmap private range");
        return NULL;
    }
    return mapping;
}

static uint64_t
exercise_private_memory(volatile uint8_t *memory)
{
    uint64_t digest = 1469598103934665603ULL;
    for (size_t page = 0; page < TEST_PAGES; ++page) {
        size_t offset = page * PAGE_SIZE_4K;
        memory[offset] = (uint8_t)(page * 17 + 3);
        digest ^= memory[offset];
        digest *= 1099511628211ULL;
    }
    return digest;
}

int
main(int argc, char **argv)
{
    const uint32_t asid = 1;
    uint64_t flags = SEV_FLAG_ES | SEV_FLAG_SNP;
    uint64_t private_base = 0;

    if (argc >= 2)
        private_base = strtoull(argv[1], NULL, 0);
    if (argc >= 3)
        flags = strtoull(argv[2], NULL, 0);

    printf("gem5 AMD SEV test: ASID=%u flags=%#" PRIx64 "\n", asid, flags);

    volatile uint8_t *private_memory = NULL;
    if (private_base) {
        private_memory = map_private_memory(private_base);
        if (!private_memory) {
            fprintf(stderr, "Cannot test private/RMP access\n");
            return 2;
        }

        const uint64_t attributes =
            RMP_ATTR_ASID(asid) | RMP_ATTR_PAGE_TYPE(0) |
            RMP_ATTR_WRITABLE;
        for (size_t page = 0; page < TEST_PAGES; ++page) {
            uint64_t address = private_base + page * PAGE_SIZE_4K;
            if (!m5_snp_rmpupdate(address, address, attributes)) {
                fprintf(stderr, "RMPUPDATE failed for %#" PRIx64 "\n", address);
                return 3;
            }
        }
    }

    /* vmsa_gpa=0 is sufficient for the timing-only SEV-ES model. */
    m5_sev_activate(asid, 0, flags);

    if (private_memory && (flags & SEV_FLAG_SNP)) {
        for (size_t page = 0; page < TEST_PAGES; ++page) {
            uint64_t address = private_base + page * PAGE_SIZE_4K;
            if (!m5_snp_pvalidate(address, address, 1)) {
                fprintf(stderr, "PVALIDATE failed for %#" PRIx64 "\n", address);
                return 4;
            }
        }
    }

    uint64_t digest = private_memory ?
        exercise_private_memory(private_memory) : 0;
    m5_sev_deactivate();

    if (private_memory) {
        for (size_t page = 0; page < TEST_PAGES; ++page) {
            uint64_t address = private_base + page * PAGE_SIZE_4K;
            if (!m5_snp_rmpremove(address, asid)) {
                fprintf(stderr, "RMPREMOVE failed for %#" PRIx64 "\n", address);
                return 5;
            }
        }
        munmap((void *)private_memory, TEST_SIZE);
    }

    printf("SEV lifecycle complete; digest=%#" PRIx64 "\n", digest);
    return 0;
}
