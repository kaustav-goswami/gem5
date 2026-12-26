# Static SE-mode binaries. SSE2 and AES-NI only: gem5 does not implement AVX.
CC ?= gcc
CFLAGS = -O2 -static -march=x86-64 -maes -Wall -Wno-unused-function
PROGS = exp_swenc app_stream app_gups orig_stream orig_gups

all: $(PROGS)

exp_swenc: exp_swenc.c edm_common.h
	$(CC) $(CFLAGS) $< -o $@

app_%: app_%.c edm_app.h edm_common.h
	$(CC) $(CFLAGS) $< -o $@ -pthread

# The unmodified programs, as a cross-check of the ports. STREAM is scaled
# down to 2 MiB arrays and two iterations.
orig_stream: ../../progs/stream.c
	$(CC) -O2 -static -march=x86-64 -DSTREAM_ARRAY_SIZE=262144 -DNTIMES=2 $< -o $@

orig_gups: ../../progs/gups.c
	$(CC) -O2 -static -march=x86-64 -fopenmp $< -o $@

clean:
	rm -f $(PROGS)
