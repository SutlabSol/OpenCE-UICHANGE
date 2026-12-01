/* PORT_ZSTD.C - Portable single-unit Zstandard 1.5.7 common + decompress + compress wrapper. */
#include "port_zstd.h"

#include <stdlib.h>

#define DEBUGLEVEL 0
#define MEM_MODULE
#undef XXH_NAMESPACE
#define XXH_NAMESPACE ZSTD_
#undef XXH_PRIVATE_API
#define XXH_PRIVATE_API
#undef XXH_INLINE_ALL
#define XXH_INLINE_ALL
#define ZSTD_LEGACY_SUPPORT 0
#define ZSTD_STRIP_ERROR_STRINGS
#define ZSTD_TRACE 0
#define ZSTD_DISABLE_ASM 1
#define ZSTD_DEPS_NEED_MALLOC
/* (no SIMD headers: guests and deterministic netcode builds do not rely on intrinsics) */
#define ZSTD_NO_INTRINSICS

#include "../../third_party/zstd/lib/common/zstd_deps.h"
#include "../../third_party/zstd/lib/common/debug.c"
#include "../../third_party/zstd/lib/common/entropy_common.c"
#include "../../third_party/zstd/lib/common/error_private.c"
#include "../../third_party/zstd/lib/common/fse_decompress.c"
#include "../../third_party/zstd/lib/common/zstd_common.c"

#include "../../third_party/zstd/lib/decompress/huf_decompress.c"
#include "../../third_party/zstd/lib/decompress/zstd_ddict.c"
#include "../../third_party/zstd/lib/decompress/zstd_decompress.c"
#include "../../third_party/zstd/lib/decompress/zstd_decompress_block.c"

#include "../../third_party/zstd/lib/compress/hist.c"
#include "../../third_party/zstd/lib/compress/fse_compress.c"
#include "../../third_party/zstd/lib/compress/huf_compress.c"
#include "../../third_party/zstd/lib/compress/zstd_compress_literals.c"
#include "../../third_party/zstd/lib/compress/zstd_compress_sequences.c"
#include "../../third_party/zstd/lib/compress/zstd_compress_superblock.c"
#include "../../third_party/zstd/lib/compress/zstd_fast.c"
#include "../../third_party/zstd/lib/compress/zstd_double_fast.c"
#include "../../third_party/zstd/lib/compress/zstd_lazy.c"
#include "../../third_party/zstd/lib/compress/zstd_opt.c"
#include "../../third_party/zstd/lib/compress/zstd_ldm.c"
#include "../../third_party/zstd/lib/compress/zstd_preSplit.c"
#include "../../third_party/zstd/lib/compress/zstd_compress.c"

size_t port_zstd_compress_bound(size_t src_size)
{
	return ZSTD_compressBound(src_size);
}

size_t port_zstd_compress(void *dst, size_t dst_cap, void const *src, size_t src_size, int level)
{
	ZSTD_CCtx *cctx;
	size_t rc;

	if (!dst || (!src && src_size > 0))
		return 0;
	cctx = ZSTD_createCCtx();
	if (!cctx)
		return 0;
	rc = ZSTD_CCtx_setParameter(cctx, ZSTD_c_compressionLevel, level);
	if (!ZSTD_isError(rc))
		rc = ZSTD_CCtx_setParameter(cctx, ZSTD_c_checksumFlag, 1);
	if (!ZSTD_isError(rc))
		rc = ZSTD_compress2(cctx, dst, dst_cap, src, src_size);
	ZSTD_freeCCtx(cctx);
	return ZSTD_isError(rc) ? 0 : rc;
}

int port_zstd_decompress_exact(void *dst, size_t expected_size, void const *src, size_t src_size)
{
	unsigned long long frame_size;
	size_t rc;

	if (!src || !src_size || (!dst && expected_size > 0))
		return 0;
	frame_size = ZSTD_getFrameContentSize(src, src_size);
	if (frame_size != ZSTD_CONTENTSIZE_UNKNOWN &&
		frame_size != ZSTD_CONTENTSIZE_ERROR &&
		frame_size != (unsigned long long)expected_size)
	{
		return 0;
	}
	rc = ZSTD_decompress(dst, expected_size, src, src_size);
	return !ZSTD_isError(rc) && rc == expected_size ? 1 : 0;
}
