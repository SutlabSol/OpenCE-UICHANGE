/* FORGE_DELTA.H - Trailer-only FGD1 delta extraction and reconstruction for Forge maps. */
#ifndef FORGE_DELTA_H
#define FORGE_DELTA_H

#define FORGE_DELTA_MAGIC "FGD1"
#define FORGE_DELTA_VERSION 1u
#define FORGE_DELTA_HEADER_BYTES 0x800u
#define FORGE_DELTA_MAX_TRAILER (16u * 1024u * 1024u)
#define FORGE_DELTA_MAX_STEM 63u
#define FORGE_DELTA_FLAG_ZLIB 1u

/* Returns 1 if stem is a canonical [a-zA-Z0-9_-]{1,63} base map name with no traversal or extension. */
int forge_delta_validate_stem(char const *stem);

/* Inspects an Xbox v5 or CE v609 Forge map for an FLG1 trailer and validated "Base Map: <stem>" line. */
int forge_delta_inspect_map(char const *map_path, char *base_stem_out, unsigned long stem_cap,
	unsigned long *state_foff_out);

/* Computes base-body BLAKE2b ([0x800..body_end)) and/or exact map_share piece-merkle BLAKE2b over a file. */
int forge_delta_compute_hashes(char const *path, unsigned long body_end_offset,
	unsigned char body_hash_out[32], unsigned char full_share_hash_out[32], unsigned long *file_size_out);

/* Extracts an FGD1 trailer-only delta if [0x800..base_size) matches base_map_path byte-for-byte. */
int forge_delta_extract(char const *forge_map_path, char const *base_map_path, char const *delta_out_path,
	unsigned char full_share_hash_out[32], unsigned char base_body_hash_out[32],
	unsigned long *base_size_out, unsigned long *delta_size_out);

/* Reads and validates an FGD1 delta header without reading or writing the full trailer. */
int forge_delta_peek(char const *delta_path, char *base_stem_out, unsigned long stem_cap,
	unsigned long *base_size_out, unsigned char base_body_hash_out[32],
	unsigned long *full_size_out, unsigned char full_share_hash_out[32]);

/* Reconstructs a complete Forge map from base_map_path + delta_path, verifying all BLAKE2b digests. */
int forge_delta_reconstruct(char const *base_map_path, char const *delta_path, char const *output_path,
	unsigned char const expected_full_hash[32]);

#endif
