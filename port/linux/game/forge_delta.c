/* FORGE_DELTA.C - Trailer-only FGD1 delta extraction and verified reconstruction for Forge maps. */
#include "forge_delta.h"
#include "../../third_party/monocypher/monocypher.h"
#include "../../third_party/zlib/zlib_prefixed.h"

#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define FORGE_DELTA_PIECE_BYTES 0x40000u
#define FORGE_DELTA_CHUNK_BYTES 0x10000u
#define FORGE_HEADER_SIG_HEAD 0x68656164u
#define FORGE_HEADER_SIG_FLG1 0x464C4731u

struct fgd1_parsed
{
	uint32_t flags;
	char base_stem[FORGE_DELTA_MAX_STEM + 1u];
	uint32_t base_file_size;
	uint8_t base_body_hash[32];
	uint32_t full_file_size;
	uint8_t full_share_hash[32];
	uint8_t header_2048[FORGE_DELTA_HEADER_BYTES];
	uint32_t trailer_raw_size;
	uint32_t trailer_wire_size;
	long payload_offset;
};

static uint16_t read_u16_le(uint8_t const *p)
{
	return (uint16_t)p[0] | ((uint16_t)p[1] << 8);
}

static uint32_t read_u32_le(uint8_t const *p)
{
	return (uint32_t)p[0] | ((uint32_t)p[1] << 8) | ((uint32_t)p[2] << 16) | ((uint32_t)p[3] << 24);
}

static void write_u16_le(uint8_t *p, uint16_t v)
{
	p[0] = (uint8_t)v;
	p[1] = (uint8_t)(v >> 8);
}

static void write_u32_le(uint8_t *p, uint32_t v)
{
	p[0] = (uint8_t)v;
	p[1] = (uint8_t)(v >> 8);
	p[2] = (uint8_t)(v >> 16);
	p[3] = (uint8_t)(v >> 24);
}

static int file_length_u32(FILE *f, uint32_t *size_out)
{
	long pos;

	if (!f || fseek(f, 0, SEEK_END) != 0)
		return 0;
	pos = ftell(f);
	if (pos < 0 || (unsigned long)pos > 0x7FFFFFFFUL || fseek(f, 0, SEEK_SET) != 0)
		return 0;
	*size_out = (uint32_t)pos;
	return 1;
}

static int read_exact(FILE *f, void *buf, size_t size)
{
	return size == 0 || fread(buf, 1, size, f) == size;
}

static int write_exact(FILE *f, void const *buf, size_t size)
{
	return size == 0 || fwrite(buf, 1, size, f) == size;
}

static void normalize_lower(char *s)
{
	while (*s)
	{
		if (*s >= 'A' && *s <= 'Z')
			*s = (char)(*s - 'A' + 'a');
		s++;
	}
}

int forge_delta_validate_stem(char const *stem)
{
	size_t i;
	size_t len;

	if (!stem)
		return 0;
	len = strlen(stem);
	if (len == 0 || len > FORGE_DELTA_MAX_STEM)
		return 0;
	for (i = 0; i < len; i++)
	{
		unsigned char c = (unsigned char)stem[i];
		int ok = (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') ||
			(c >= '0' && c <= '9') || c == '_' || c == '-';
		if (!ok)
			return 0;
	}
	return 1;
}

int forge_delta_inspect_map(char const *map_path, char *base_stem_out, unsigned long stem_cap,
	unsigned long *state_foff_out)
{
	FILE *f;
	uint8_t hdr[0x200];
	uint32_t file_size = 0;
	uint32_t state_foff;
	uint32_t state_size;
	uint32_t scan_len;
	char *text;
	char const *bm;
	char stem[FORGE_DELTA_MAX_STEM + 1u];
	size_t si = 0;

	if (!map_path)
		return 0;
	f = fopen(map_path, "rb");
	if (!f)
		return 0;
	if (!file_length_u32(f, &file_size) || file_size < FORGE_DELTA_HEADER_BYTES ||
		!read_exact(f, hdr, sizeof(hdr)))
	{
		fclose(f);
		return 0;
	}
	if (read_u32_le(hdr + 0x00u) != FORGE_HEADER_SIG_HEAD ||
		read_u32_le(hdr + 0x1FCu) != FORGE_HEADER_SIG_FLG1)
	{
		fclose(f);
		return 0;
	}
	state_foff = read_u32_le(hdr + 0x1E4u);
	state_size = read_u32_le(hdr + 0x1E8u);
	if (state_foff < FORGE_DELTA_HEADER_BYTES || state_foff >= file_size ||
		state_size == 0 || state_size > FORGE_DELTA_MAX_TRAILER ||
		state_size > file_size - state_foff)
	{
		fclose(f);
		return 0;
	}
	scan_len = state_size < 65536u ? state_size : 65536u;
	text = (char *)malloc((size_t)scan_len + 1u);
	if (!text)
	{
		fclose(f);
		return 0;
	}
	if (fseek(f, (long)state_foff, SEEK_SET) != 0 || !read_exact(f, text, scan_len))
	{
		free(text);
		fclose(f);
		return 0;
	}
	fclose(f);
	text[scan_len] = '\0';
	bm = strstr(text, "Base Map: ");
	if (!bm)
	{
		free(text);
		return 0;
	}
	bm += 10;
	while (bm[si] && bm[si] != '\r' && bm[si] != '\n' && si < FORGE_DELTA_MAX_STEM)
	{
		stem[si] = bm[si];
		si++;
	}
	stem[si] = '\0';
	if (bm[si] && bm[si] != '\r' && bm[si] != '\n')
	{
		free(text);
		return 0;
	}
	free(text);
	normalize_lower(stem);
	if (!forge_delta_validate_stem(stem))
		return 0;
	if (base_stem_out && stem_cap > 0)
	{
		if (strlen(stem) + 1u > stem_cap)
			return 0;
		strcpy(base_stem_out, stem);
	}
	if (state_foff_out)
		*state_foff_out = (unsigned long)state_foff;
	return 1;
}

int forge_delta_compute_hashes(char const *path, unsigned long body_end_offset,
	unsigned char body_hash_out[32], unsigned char full_share_hash_out[32], unsigned long *file_size_out)
{
	FILE *f;
	uint32_t file_size = 0;
	uint8_t *piece_buf;
	crypto_blake2b_ctx body_ctx;
	crypto_blake2b_ctx merkle_ctx;
	uint8_t prefix[16];
	uint32_t offset = 0;

	if (!path)
		return 0;
	f = fopen(path, "rb");
	if (!f)
		return 0;
	if (!file_length_u32(f, &file_size))
	{
		fclose(f);
		return 0;
	}
	if (body_hash_out && (body_end_offset < FORGE_DELTA_HEADER_BYTES || body_end_offset > file_size))
	{
		fclose(f);
		return 0;
	}
	piece_buf = (uint8_t *)malloc(FORGE_DELTA_PIECE_BYTES);
	if (!piece_buf)
	{
		fclose(f);
		return 0;
	}
	if (body_hash_out)
		crypto_blake2b_init(&body_ctx, 32);
	if (full_share_hash_out)
	{
		memcpy(prefix, "OpenCE map 1", 12);
		write_u32_le(prefix + 12, file_size);
		crypto_blake2b_init(&merkle_ctx, 32);
		crypto_blake2b_update(&merkle_ctx, prefix, sizeof(prefix));
	}
	while (offset < file_size)
	{
		uint32_t take = file_size - offset;
		uint8_t piece_digest[32];

		if (take > FORGE_DELTA_PIECE_BYTES)
			take = FORGE_DELTA_PIECE_BYTES;
		if (!read_exact(f, piece_buf, take))
		{
			free(piece_buf);
			fclose(f);
			return 0;
		}
		if (body_hash_out && offset + take > FORGE_DELTA_HEADER_BYTES && offset < body_end_offset)
		{
			uint32_t start = offset < FORGE_DELTA_HEADER_BYTES ? FORGE_DELTA_HEADER_BYTES - offset : 0u;
			uint32_t end = offset + take > body_end_offset ? body_end_offset - offset : take;
			if (end > start)
				crypto_blake2b_update(&body_ctx, piece_buf + start, (size_t)(end - start));
		}
		if (full_share_hash_out)
		{
			crypto_blake2b(piece_digest, 32, piece_buf, take);
			crypto_blake2b_update(&merkle_ctx, piece_digest, 32);
		}
		offset += take;
	}
	free(piece_buf);
	fclose(f);
	if (body_hash_out)
		crypto_blake2b_final(&body_ctx, body_hash_out);
	if (full_share_hash_out)
		crypto_blake2b_final(&merkle_ctx, full_share_hash_out);
	if (file_size_out)
		*file_size_out = (unsigned long)file_size;
	return 1;
}

static int parse_fgd1_header(FILE *f, uint32_t file_size, struct fgd1_parsed *out)
{
	uint8_t fixed[14];
	uint16_t stem_len;
	uint8_t tail[8];
	uint32_t need;

	memset(out, 0, sizeof(*out));
	if (file_size < 14u + 1u + 84u + FORGE_DELTA_HEADER_BYTES + 8u)
		return 0;
	if (fseek(f, 0, SEEK_SET) != 0 || !read_exact(f, fixed, sizeof(fixed)))
		return 0;
	if (memcmp(fixed, FORGE_DELTA_MAGIC, 4) != 0)
		return 0;
	if (read_u32_le(fixed + 4) != FORGE_DELTA_VERSION)
		return 0;
	out->flags = read_u32_le(fixed + 8);
	if ((out->flags & ~FORGE_DELTA_FLAG_ZLIB) != 0)
		return 0;
	stem_len = read_u16_le(fixed + 12);
	if (stem_len == 0 || stem_len > FORGE_DELTA_MAX_STEM)
		return 0;
	need = 14u + (uint32_t)stem_len + 72u + FORGE_DELTA_HEADER_BYTES + 8u;
	if (file_size < need)
		return 0;
	if (!read_exact(f, out->base_stem, stem_len))
		return 0;
	out->base_stem[stem_len] = '\0';
	if (!forge_delta_validate_stem(out->base_stem))
		return 0;
	{
		uint8_t hashes[72];
		if (!read_exact(f, hashes, sizeof(hashes)))
			return 0;
		out->base_file_size = read_u32_le(hashes + 0);
		memcpy(out->base_body_hash, hashes + 4, 32);
		out->full_file_size = read_u32_le(hashes + 36);
		memcpy(out->full_share_hash, hashes + 40, 32);
	}
	if (out->base_file_size < FORGE_DELTA_HEADER_BYTES || out->full_file_size < out->base_file_size)
		return 0;
	if (!read_exact(f, out->header_2048, FORGE_DELTA_HEADER_BYTES))
		return 0;
	if (!read_exact(f, tail, sizeof(tail)))
		return 0;
	out->trailer_raw_size = read_u32_le(tail + 0);
	out->trailer_wire_size = read_u32_le(tail + 4);
	if (out->trailer_raw_size > FORGE_DELTA_MAX_TRAILER ||
		out->trailer_wire_size > FORGE_DELTA_MAX_TRAILER ||
		out->trailer_raw_size != out->full_file_size - out->base_file_size)
		return 0;
	if ((out->flags & FORGE_DELTA_FLAG_ZLIB) == 0 && out->trailer_wire_size != out->trailer_raw_size)
		return 0;
	if (need + out->trailer_wire_size != file_size)
		return 0;
	out->payload_offset = (long)need;
	return 1;
}

int forge_delta_peek(char const *delta_path, char *base_stem_out, unsigned long stem_cap,
	unsigned long *base_size_out, unsigned char base_body_hash_out[32],
	unsigned long *full_size_out, unsigned char full_share_hash_out[32])
{
	FILE *f;
	uint32_t file_size = 0;
	struct fgd1_parsed parsed;

	if (!delta_path)
		return 0;
	f = fopen(delta_path, "rb");
	if (!f)
		return 0;
	if (!file_length_u32(f, &file_size) || !parse_fgd1_header(f, file_size, &parsed))
	{
		fclose(f);
		return 0;
	}
	fclose(f);
	if (base_stem_out && stem_cap > 0)
	{
		if (strlen(parsed.base_stem) + 1u > stem_cap)
			return 0;
		strcpy(base_stem_out, parsed.base_stem);
	}
	if (base_size_out)
		*base_size_out = (unsigned long)parsed.base_file_size;
	if (base_body_hash_out)
		memcpy(base_body_hash_out, parsed.base_body_hash, 32);
	if (full_size_out)
		*full_size_out = (unsigned long)parsed.full_file_size;
	if (full_share_hash_out)
		memcpy(full_share_hash_out, parsed.full_share_hash, 32);
	return 1;
}

int forge_delta_extract(char const *forge_map_path, char const *base_map_path, char const *delta_out_path,
	unsigned char full_share_hash_out[32], unsigned char base_body_hash_out[32],
	unsigned long *base_size_out, unsigned long *delta_size_out)
{
	char stem[FORGE_DELTA_MAX_STEM + 1u];
	unsigned long state_foff = 0;
	FILE *ff = NULL;
	FILE *bf = NULL;
	FILE *df = NULL;
	uint32_t forge_size = 0;
	uint32_t base_size = 0;
	uint32_t trailer_raw_size;
	uint32_t trailer_wire_size;
	uint32_t flags = 0;
	uint8_t header_2048[FORGE_DELTA_HEADER_BYTES];
	uint8_t *forge_chunk = NULL;
	uint8_t *base_chunk = NULL;
	uint8_t *piece_buf = NULL;
	uint8_t *trailer_raw = NULL;
	uint8_t *trailer_wire = NULL;
	uint32_t piece_fill = 0;
	uint32_t pos = 0;
	crypto_blake2b_ctx body_ctx;
	crypto_blake2b_ctx merkle_ctx;
	uint8_t base_body_hash[32];
	uint8_t full_share_hash[32];
	int ok = 0;

	if (!forge_map_path || !base_map_path || !delta_out_path)
		return 0;
	if (!forge_delta_inspect_map(forge_map_path, stem, sizeof(stem), &state_foff))
		return 0;
	ff = fopen(forge_map_path, "rb");
	bf = fopen(base_map_path, "rb");
	if (!ff || !bf)
		goto cleanup;
	if (!file_length_u32(ff, &forge_size) || !file_length_u32(bf, &base_size))
		goto cleanup;
	if ((unsigned long)base_size != state_foff || base_size < FORGE_DELTA_HEADER_BYTES ||
		forge_size <= base_size)
		goto cleanup;
	trailer_raw_size = forge_size - base_size;
	if (trailer_raw_size > FORGE_DELTA_MAX_TRAILER)
		goto cleanup;

	forge_chunk = (uint8_t *)malloc(FORGE_DELTA_CHUNK_BYTES);
	base_chunk = (uint8_t *)malloc(FORGE_DELTA_CHUNK_BYTES);
	piece_buf = (uint8_t *)malloc(FORGE_DELTA_PIECE_BYTES);
	trailer_raw = (uint8_t *)malloc(trailer_raw_size);
	if (!forge_chunk || !base_chunk || !piece_buf || !trailer_raw)
		goto cleanup;

	{
		uint8_t prefix[16];
		memcpy(prefix, "OpenCE map 1", 12);
		write_u32_le(prefix + 12, forge_size);
		crypto_blake2b_init(&merkle_ctx, 32);
		crypto_blake2b_update(&merkle_ctx, prefix, sizeof(prefix));
	}
	crypto_blake2b_init(&body_ctx, 32);

	if (!read_exact(ff, header_2048, FORGE_DELTA_HEADER_BYTES) ||
		!read_exact(bf, base_chunk, FORGE_DELTA_HEADER_BYTES))
		goto cleanup;
	memcpy(piece_buf, header_2048, FORGE_DELTA_HEADER_BYTES);
	piece_fill = FORGE_DELTA_HEADER_BYTES;
	pos = FORGE_DELTA_HEADER_BYTES;

	while (pos < base_size)
	{
		uint32_t take = base_size - pos;
		uint32_t off = 0;

		if (take > FORGE_DELTA_CHUNK_BYTES)
			take = FORGE_DELTA_CHUNK_BYTES;
		if (!read_exact(ff, forge_chunk, take) || !read_exact(bf, base_chunk, take))
			goto cleanup;
		if (memcmp(forge_chunk, base_chunk, take) != 0)
			goto cleanup;
		crypto_blake2b_update(&body_ctx, base_chunk, take);
		while (off < take)
		{
			uint32_t room = FORGE_DELTA_PIECE_BYTES - piece_fill;
			uint32_t step = take - off < room ? take - off : room;
			memcpy(piece_buf + piece_fill, forge_chunk + off, step);
			piece_fill += step;
			off += step;
			if (piece_fill == FORGE_DELTA_PIECE_BYTES)
			{
				uint8_t pd[32];
				crypto_blake2b(pd, 32, piece_buf, FORGE_DELTA_PIECE_BYTES);
				crypto_blake2b_update(&merkle_ctx, pd, 32);
				piece_fill = 0;
			}
		}
		pos += take;
	}
	crypto_blake2b_final(&body_ctx, base_body_hash);

	if (!read_exact(ff, trailer_raw, trailer_raw_size))
		goto cleanup;
	{
		uint32_t off = 0;
		while (off < trailer_raw_size)
		{
			uint32_t room = FORGE_DELTA_PIECE_BYTES - piece_fill;
			uint32_t step = trailer_raw_size - off < room ? trailer_raw_size - off : room;
			memcpy(piece_buf + piece_fill, trailer_raw + off, step);
			piece_fill += step;
			off += step;
			if (piece_fill == FORGE_DELTA_PIECE_BYTES)
			{
				uint8_t pd[32];
				crypto_blake2b(pd, 32, piece_buf, FORGE_DELTA_PIECE_BYTES);
				crypto_blake2b_update(&merkle_ctx, pd, 32);
				piece_fill = 0;
			}
		}
		if (piece_fill > 0)
		{
			uint8_t pd[32];
			crypto_blake2b(pd, 32, piece_buf, piece_fill);
			crypto_blake2b_update(&merkle_ctx, pd, 32);
		}
	}
	crypto_blake2b_final(&merkle_ctx, full_share_hash);

	trailer_wire = trailer_raw;
	trailer_wire_size = trailer_raw_size;
	if (trailer_raw_size >= 32u)
	{
		z_stream strm;
		memset(&strm, 0, sizeof(strm));
		if (z_deflateInit(&strm, 6) == Z_OK)
		{
			uLongf cap = z_deflateBound(&strm, trailer_raw_size);
			uint8_t *comp = (uint8_t *)malloc(cap);
			if (comp)
			{
				strm.next_in = (Bytef *)trailer_raw;
				strm.avail_in = (uInt)trailer_raw_size;
				strm.next_out = (Bytef *)comp;
				strm.avail_out = (uInt)cap;
				if (z_deflate(&strm, Z_FINISH) == Z_STREAM_END && strm.avail_in == 0 &&
					strm.total_out > 0 && strm.total_out < trailer_raw_size)
				{
					trailer_wire = comp;
					trailer_wire_size = (uint32_t)strm.total_out;
					flags = FORGE_DELTA_FLAG_ZLIB;
				}
				if (trailer_wire != comp)
					free(comp);
			}
			z_deflateEnd(&strm);
		}
	}

	df = fopen(delta_out_path, "wb");
	if (!df)
		goto cleanup;
	{
		uint16_t stem_len = (uint16_t)strlen(stem);
		uint8_t fixed[14];
		uint8_t hashes[72];
		uint8_t tail[8];

		memcpy(fixed, FORGE_DELTA_MAGIC, 4);
		write_u32_le(fixed + 4, FORGE_DELTA_VERSION);
		write_u32_le(fixed + 8, flags);
		write_u16_le(fixed + 12, stem_len);
		write_u32_le(hashes + 0, base_size);
		memcpy(hashes + 4, base_body_hash, 32);
		write_u32_le(hashes + 36, forge_size);
		memcpy(hashes + 40, full_share_hash, 32);
		write_u32_le(tail + 0, trailer_raw_size);
		write_u32_le(tail + 4, trailer_wire_size);

		if (!write_exact(df, fixed, sizeof(fixed)) ||
			!write_exact(df, stem, stem_len) ||
			!write_exact(df, hashes, sizeof(hashes)) ||
			!write_exact(df, header_2048, FORGE_DELTA_HEADER_BYTES) ||
			!write_exact(df, tail, sizeof(tail)) ||
			!write_exact(df, trailer_wire, trailer_wire_size))
			goto cleanup;
		if (fflush(df) != 0)
			goto cleanup;
	}
	if (full_share_hash_out)
		memcpy(full_share_hash_out, full_share_hash, 32);
	if (base_body_hash_out)
		memcpy(base_body_hash_out, base_body_hash, 32);
	if (base_size_out)
		*base_size_out = (unsigned long)base_size;
	if (delta_size_out)
		*delta_size_out = 14ul + (unsigned long)strlen(stem) + 72ul + FORGE_DELTA_HEADER_BYTES + 8ul + trailer_wire_size;
	ok = 1;

cleanup:
	if (df)
	{
		fclose(df);
		if (!ok)
			remove(delta_out_path);
	}
	if (bf)
		fclose(bf);
	if (ff)
		fclose(ff);
	if (trailer_wire && trailer_wire != trailer_raw)
		free(trailer_wire);
	free(trailer_raw);
	free(piece_buf);
	free(base_chunk);
	free(forge_chunk);
	return ok;
}

int forge_delta_reconstruct(char const *base_map_path, char const *delta_path, char const *output_path,
	unsigned char const expected_full_hash[32])
{
	FILE *df = NULL;
	FILE *bf = NULL;
	FILE *of = NULL;
	uint32_t delta_file_size = 0;
	uint32_t base_actual_size = 0;
	struct fgd1_parsed parsed;
	uint8_t *chunk = NULL;
	uint8_t *piece_buf = NULL;
	uint8_t *trailer_wire = NULL;
	uint8_t *trailer_raw = NULL;
	uint32_t piece_fill = 0;
	uint32_t pos;
	crypto_blake2b_ctx body_ctx;
	crypto_blake2b_ctx merkle_ctx;
	uint8_t got_body[32];
	uint8_t got_full[32];
	int ok = 0;

	if (!base_map_path || !delta_path || !output_path)
		return 0;
	df = fopen(delta_path, "rb");
	if (!df)
		return 0;
	if (!file_length_u32(df, &delta_file_size) || !parse_fgd1_header(df, delta_file_size, &parsed))
		goto cleanup;
	if (expected_full_hash && memcmp(parsed.full_share_hash, expected_full_hash, 32) != 0)
		goto cleanup;

	bf = fopen(base_map_path, "rb");
	if (!bf || !file_length_u32(bf, &base_actual_size) || base_actual_size != parsed.base_file_size)
		goto cleanup;

	chunk = (uint8_t *)malloc(FORGE_DELTA_CHUNK_BYTES);
	piece_buf = (uint8_t *)malloc(FORGE_DELTA_PIECE_BYTES);
	trailer_wire = (uint8_t *)malloc(parsed.trailer_wire_size ? parsed.trailer_wire_size : 1u);
	trailer_raw = (uint8_t *)malloc(parsed.trailer_raw_size ? parsed.trailer_raw_size : 1u);
	if (!chunk || !piece_buf || !trailer_wire || !trailer_raw)
		goto cleanup;

	if (fseek(df, parsed.payload_offset, SEEK_SET) != 0 ||
		!read_exact(df, trailer_wire, parsed.trailer_wire_size))
		goto cleanup;

	if ((parsed.flags & FORGE_DELTA_FLAG_ZLIB) != 0)
	{
		z_stream strm;
		int rc;
		memset(&strm, 0, sizeof(strm));
		if (z_inflateInit(&strm) != Z_OK)
			goto cleanup;
		strm.next_in = (Bytef *)trailer_wire;
		strm.avail_in = (uInt)parsed.trailer_wire_size;
		strm.next_out = (Bytef *)trailer_raw;
		strm.avail_out = (uInt)parsed.trailer_raw_size;
		rc = z_inflate(&strm, Z_FINISH);
		if (rc != Z_STREAM_END || strm.avail_in != 0 || strm.total_out != parsed.trailer_raw_size)
		{
			z_inflateEnd(&strm);
			goto cleanup;
		}
		z_inflateEnd(&strm);
	}
	else
	{
		memcpy(trailer_raw, trailer_wire, parsed.trailer_raw_size);
	}

	of = fopen(output_path, "wb");
	if (!of)
		goto cleanup;

	{
		uint8_t prefix[16];
		memcpy(prefix, "OpenCE map 1", 12);
		write_u32_le(prefix + 12, parsed.full_file_size);
		crypto_blake2b_init(&merkle_ctx, 32);
		crypto_blake2b_update(&merkle_ctx, prefix, sizeof(prefix));
	}
	crypto_blake2b_init(&body_ctx, 32);

	if (fseek(bf, (long)FORGE_DELTA_HEADER_BYTES, SEEK_SET) != 0 ||
		!write_exact(of, parsed.header_2048, FORGE_DELTA_HEADER_BYTES))
		goto cleanup;
	memcpy(piece_buf, parsed.header_2048, FORGE_DELTA_HEADER_BYTES);
	piece_fill = FORGE_DELTA_HEADER_BYTES;
	pos = FORGE_DELTA_HEADER_BYTES;

	while (pos < parsed.base_file_size)
	{
		uint32_t take = parsed.base_file_size - pos;
		uint32_t off = 0;

		if (take > FORGE_DELTA_CHUNK_BYTES)
			take = FORGE_DELTA_CHUNK_BYTES;
		if (!read_exact(bf, chunk, take) || !write_exact(of, chunk, take))
			goto cleanup;
		crypto_blake2b_update(&body_ctx, chunk, take);
		while (off < take)
		{
			uint32_t room = FORGE_DELTA_PIECE_BYTES - piece_fill;
			uint32_t step = take - off < room ? take - off : room;
			memcpy(piece_buf + piece_fill, chunk + off, step);
			piece_fill += step;
			off += step;
			if (piece_fill == FORGE_DELTA_PIECE_BYTES)
			{
				uint8_t pd[32];
				crypto_blake2b(pd, 32, piece_buf, FORGE_DELTA_PIECE_BYTES);
				crypto_blake2b_update(&merkle_ctx, pd, 32);
				piece_fill = 0;
			}
		}
		pos += take;
	}
	crypto_blake2b_final(&body_ctx, got_body);
	if (memcmp(got_body, parsed.base_body_hash, 32) != 0)
		goto cleanup;

	if (!write_exact(of, trailer_raw, parsed.trailer_raw_size))
		goto cleanup;
	{
		uint32_t off = 0;
		while (off < parsed.trailer_raw_size)
		{
			uint32_t room = FORGE_DELTA_PIECE_BYTES - piece_fill;
			uint32_t step = parsed.trailer_raw_size - off < room ? parsed.trailer_raw_size - off : room;
			memcpy(piece_buf + piece_fill, trailer_raw + off, step);
			piece_fill += step;
			off += step;
			if (piece_fill == FORGE_DELTA_PIECE_BYTES)
			{
				uint8_t pd[32];
				crypto_blake2b(pd, 32, piece_buf, FORGE_DELTA_PIECE_BYTES);
				crypto_blake2b_update(&merkle_ctx, pd, 32);
				piece_fill = 0;
			}
		}
		if (piece_fill > 0)
		{
			uint8_t pd[32];
			crypto_blake2b(pd, 32, piece_buf, piece_fill);
			crypto_blake2b_update(&merkle_ctx, pd, 32);
		}
	}
	crypto_blake2b_final(&merkle_ctx, got_full);
	if (memcmp(got_full, parsed.full_share_hash, 32) != 0)
		goto cleanup;
	if (expected_full_hash && memcmp(got_full, expected_full_hash, 32) != 0)
		goto cleanup;
	if (fflush(of) != 0)
		goto cleanup;
	ok = 1;

cleanup:
	if (of)
	{
		fclose(of);
		if (!ok)
			remove(output_path);
	}
	if (bf)
		fclose(bf);
	if (df)
		fclose(df);
	free(trailer_raw);
	free(trailer_wire);
	free(piece_buf);
	free(chunk);
	return ok;
}
