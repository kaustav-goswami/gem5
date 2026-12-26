CC ?= gcc
CFLAGS ?= -O2 -Wall -Wextra -static -march=x86-64

PROGS = tdx_bench tdx_guest_test

all: $(PROGS)

$(PROGS): %: %.c tdx_ops.h
	$(CC) $(CFLAGS) $< -o $@

clean:
	rm -f $(PROGS)
