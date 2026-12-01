/* PORT_ZSTD.H - Single-unit Zstandard 1.5.7 compression and bounded decompression. */
#ifndef PORT_ZSTD_H
#define PORT_ZSTD_H

#include <stddef.h>

size_t port_zstd_compress_bound(size_t src_size);
size_t port_zstd_compress(void *dst, size_t dst_cap, void const *src, size_t src_size, int level);
int port_zstd_decompress_exact(void *dst, size_t expected_size, void const *src, size_t src_size);

#endif
