CC ?= gcc
CFLAGS ?= -O2 -Wall -Wextra -Werror -std=gnu11
TARGET = sev_guest_test

.PHONY: all static dynamic clean

all: static

static: sev_guest_test.c
	$(CC) $(CFLAGS) -static -o $(TARGET) $<

dynamic: sev_guest_test.c
	$(CC) $(CFLAGS) -o $(TARGET) $<

clean:
	rm -f $(TARGET)
