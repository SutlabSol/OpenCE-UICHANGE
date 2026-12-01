/* tag_share2.c's world: a client's downloaded profile and the messages it
sends the host, the host's manifest as it comes in parts. */
#include <stddef.h>
#include "harness.h"
typedef unsigned short word;
typedef word message_header;
enum { _game_connection_local, _game_connection_network_client, _game_connection_network_server };
enum { _error_silent };
enum { _map_share_file_tags = 5 };
#include "message_ids.inc"
#define TAG_MULTIPLAYER_HASH_BYTES 32
#define TAG_MULTIPLAYER_ID_DIGITS 16
#define HALO_PORT_MAXIMUM_NETWORK_MACHINES 16
#define MAP_SHARE_PATH_SIZE 256
#define MIN(a, b) ((a) < (b) ? (a) : (b))
#define csmemset memset
#define csmemcpy memcpy
#define csmemcmp memcmp
#define GET_MESSAGE_TYPE(h) (((h)>>2)&3)
struct distributed_message_header { message_header header; byte type, count; long game_time; unsigned long checkpoint_epoch; };
static int connection = _game_connection_network_client;
static int game_connection(void) { return connection; }
static int game_in_progress(void) { return 0; }
static long game_time_get(void) { return 0; }
static void error(int level, char const *format, ...) { (void)level; (void)format; }
static void build_message_header(word *header, word length, byte type, byte flags) { (void)length; (void)flags; *header = (word)(type << 2); }
static unsigned long now = 1000;
static unsigned long system_milliseconds(void) { return now; }
/* (the downloaded profile: two tags, the first's fingerprint the host's) */
static long downloaded = 3;
static int present;
static int mock_local_unreliable = 0;
static char const *mock_local_owner = "ABCD-EFGH";
static int delta_calls = 0;
static int raw_delta_calls = 0;
static int packed_delta_calls = 0;
static long last_delta_count = 0;
static long last_delta_tags[256];
static long mock_delta_built = 1;
static unsigned long mock_delta_hash_size = 200;
static int mock_hash_ok = 0;
static unsigned char last_server_sent[8192];
static word last_server_sent_size = 0;
static int server_sends = 0;
static int verify_seed_calls = 0;
static int meta_save_calls = 0;
static int archive_removed = 0;

static long port_tag_profiles_scan(void) { return 4; }
static long port_tag_profiles_downloaded_find(char const *id) { return !strcmp(id, "0123456789abcdef0123456789abcdef") ? downloaded : NONE; }
static long port_tag_profiles_tag_find_from(long profile, unsigned long group, char const *name, char const *map)
{ (void)profile; (void)map; return group == 'weap' && !strcmp(name, "weapons\\a\\a") ? 0 : group == 'actv' && !strcmp(name, "characters\\b\\b") ? 1 : NONE; }
static int port_tag_profiles_tag_fingerprint(long profile, long tag, char *digits, unsigned long size)
{ (void)profile; snprintf(digits, size, "%s", tag == 0 ? "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa" : "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"); return 1; }
static int port_tag_profiles_tag_fingerprint_seed(long profile, long tag, const char *digits)
{ (void)profile; (void)tag; (void)digits; return 1; }
static int port_tag_profiles_tag_verify_fingerprint(long profile, long tag, const char *digits)
{ (void)profile; (void)tag; (void)digits; verify_seed_calls++; return 1; }
static int port_tag_profiles_meta_save(long profile)
{ (void)profile; meta_save_calls++; return 1; }
static char const *port_tag_profiles_id(long p) { (void)p; return "0123456789abcdef0123456789abcdef"; }
static char const *port_tag_profiles_owner(long p) { (void)p; return mock_local_owner; }
static long port_tag_profiles_revision(long p) { (void)p; return 4; }
static int port_tag_profiles_unreliable(long p) { (void)p; return mock_local_unreliable; }
static int port_tag_profiles_author_count(long p) { (void)p; return 1; }
static char const *port_tag_profiles_author(long p, int a) { (void)p; (void)a; return "ABCD-EFGH"; }
static char const *port_tag_profiles_name(long p) { (void)p; return "Brutes"; }
static int port_tag_profiles_shared_present(char const *id) { (void)id; return present; }
static int port_tag_profiles_shared_unpack(char const *a, char const *id) { (void)a; (void)id; return 1; }
static int port_tag_profiles_shared_delete(char const *id) { (void)id; return 1; }
static int port_tag_profiles_shared_remove(char const *n) { (void)n; archive_removed++; return 1; }
static void port_tag_profiles_shared_path(char const *n, char *p, unsigned long s) { snprintf(p, s, "/s/%s", n); }
static long port_tag_profiles_share_manifest(char const *f, char const *id, char const *o, long r, int u, char const *const *a, int c, char *t, unsigned long s)
{ (void)f; (void)id; (void)o; (void)r; (void)u; (void)a; (void)c; snprintf(t, s, "OCEM 1\nid 0123456789abcdef0123456789abcdef\nend\n"); return (long)strlen(t); }
static long port_tag_profiles_share_manifest_from(long p, char const *f, char const *id, char const *o, long r, int u, char const *const *a, int c, char *t, unsigned long s)
{ (void)p; return port_tag_profiles_share_manifest(f, id, o, r, u, a, c, t, s); }
static int port_tag_profiles_manifest_verify(char const *m, unsigned long l) { (void)m; (void)l; return 0; }
static long port_tag_profiles_share_delta_build(char const *f, long const *t, long c, char const *a)
{ (void)f; (void)a; delta_calls++; raw_delta_calls++; last_delta_count = c; if (c > 0 && c <= 256) memcpy(last_delta_tags, t, (size_t)c * sizeof(long)); return mock_delta_built; }
static long port_tag_profiles_share_delta_build_packed(char const *f, long const *t, long c, char const *a)
{ (void)f; (void)a; delta_calls++; packed_delta_calls++; last_delta_count = c; if (c > 0 && c <= 256) memcpy(last_delta_tags, t, (size_t)c * sizeof(long)); return mock_delta_built; }
static int port_tag_profiles_downloaded_apply(long p, char const *d) { (void)p; (void)d; return 1; }
static int port_tag_profiles_downloaded_identity(long p, char const *id, char const *o, char const *const *a, int c, long r, int u, char const *s)
{ (void)p; (void)id; (void)o; (void)a; (void)c; (void)r; (void)u; (void)s; return 1; }
static int tag_publish_downloaded(char const *id, char const *action) { (void)id; (void)action; return 1; }
static unsigned char sent[8192];
static word sent_size;
static int sends;
static boolean network_distributed_server_send_to_machine_reliably(long m, void *msg, word size) { (void)m; memcpy(last_server_sent, msg, size); last_server_sent_size = size; server_sends++; return 1; }
static boolean network_distributed_client_send_reliably(void *msg, word size) { memcpy(sent, msg, size); sent_size = size; sends++; return 1; }
static boolean tag_multiplayer_archive_hash(char const *p, byte *h, unsigned long *s, byte **ph, long *pc)
{ (void)p; if (!mock_hash_ok) { *ph = NULL; *pc = 0; return 0; } memset(h, 0x33, TAG_MULTIPLAYER_HASH_BYTES); *s = mock_delta_hash_size; *ph = (byte *)malloc(32); memset(*ph, 0x44, 32); *pc = 1; return 1; }
static void tag_multiplayer_archive_hash_free(byte *piece_hashes) { if (piece_hashes) free(piece_hashes); }
static short map_share_file_hashed(char const *p, short k, unsigned long s, byte const *ph, long pc, byte const *h) { (void)p; (void)k; (void)s; (void)ph; (void)pc; (void)h; return 0; }
static void tag_multiplayer_share_name(byte const *h, char *id) { (void)h; strcpy(id, "deltaid"); }
static void tag_multiplayer_share_local_path(byte const *h, char *p, unsigned long s) { (void)h; snprintf(p, s, "/s/delta"); }
static void game_free(void *pointer) { CHECK(pointer != NULL, "free(NULL)"); free(pointer); }
#define TAG_SHARE2_SYNC 1
#define free(pointer) game_free(pointer)
#include "under_test.inc"
#undef free

static byte share_hash[32] = { 7 };

/* the manifest's text handed to the client, in parts of `part` bytes */
static void manifest_send(char const *text, unsigned long part)
{
    unsigned long total = (unsigned long)strlen(text);
    unsigned long offset;
    struct manifest_message message;

    for (offset = 0; offset < total; offset += part)
    {
        unsigned long count = MIN(part, total - offset);

        memset(&message, 0, sizeof(message));
        message.header.header = 8;
        message.header.type = _distributed_message_tag_manifest;
        message.header.count = 1;
        memcpy(message.share_hash, share_hash, sizeof(share_hash));
        message.total = total;
        message.offset = offset;
        message.count = count;
        memcpy(message.bytes, text + offset, count);
        tag_share2_handle_message(NONE, (word *)&message, (word)(MANIFEST_HEAD_BYTES + count), TRUE);
    }
}

static char const good[] =
    "OCEM 1\nid 0123456789abcdef0123456789abcdef\nowner ABCD-EFGH\nrevision 5\nunreliable 0\nname Brutes\n"
    "author ABCD-EFGH\n"
    "tag\tweap\taaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa\t100\tmap one\tweapons\\a\\a\n"
    "tag\tactv\tcccccccccccccccccccccccccccccccc\t200\tmap two\tcharacters\\b\\b\n"
    "tag\teqip\tdddddddddddddddddddddddddddddddd\t300\tmap two\tpowerups\\c\\c\n"
    "tag\tweap\t-\t0\tstock\tweapons\\pistol\\pistol\n"
    "end\n";

int main(int argc, char **argv)
{
    byte hash[32];
    unsigned long size = 0;

    CHECK(argc == 2, "case");
    char const *case_name = argv[1];
    CASE("parse") {
        manifest_send(good, 37);
        CHECK(client.complete && client.parsed, "not read");
        CHECK(client.manifest.revision == 5 && client.manifest.tag_count == 4 && client.manifest.author_count == 1,
            "fields: %ld %d", client.manifest.revision, client.manifest.tag_count);
        CHECK(client.manifest.tags[0].group == 'weap' && !strcmp(client.manifest.tags[1].map, "map two") &&
            !strcmp(client.manifest.tags[3].fingerprint, "-"), "tags");
        return 0;
    }
    CASE("ask") {
        struct delta_request_message *request = (struct delta_request_message *)sent;

        manifest_send(good, 4000);
        CHECK(tag_share2_client_plan(share_hash, "x", hash, &size) == _tag_share2_wait && sends == 1, "not asked");
        /* (the first's fingerprint is the host's; the second's differs; the third is not here; the stock one has none) */
        CHECK(request->count == 2 && request->tags[0] == 1 && request->tags[1] == 2, "asked for: %d", request->count);
        CHECK(tag_share2_client_plan(share_hash, "x", hash, &size) == _tag_share2_wait && sends == 1, "asked again at once");
        now += 20000;
        tag_share2_client_plan(share_hash, "x", hash, &size);
        CHECK(sends == 2, "not asked again");
        /* (the answer: the delta to download) */
        {
            struct delta_offer_message offer;

            memset(&offer, 0, sizeof(offer));
            offer.header.header = 8;
            offer.header.type = _distributed_message_tag_delta_offer;
            offer.header.count = 1;
            memcpy(offer.share_hash, share_hash, 32);
            offer.delta_hash[0] = 9;
            offer.size = 1234;
            offer.made = 1;
            tag_share2_handle_message(NONE, (word *)&offer, sizeof(offer), TRUE);
        }
        CHECK(tag_share2_client_plan(share_hash, "x", hash, &size) == _tag_share2_delta && size == 1234 && hash[0] == 9,
            "the delta not downloaded");
        CHECK(tag_share2_downloaded(hash, "x"), "the delta not taken");
        return 0;
    }
    CASE("none-of-it") {
        /* (no downloaded profile of the id; no manifest; another share's) */
        downloaded = NONE;
        manifest_send(good, 4000);
        CHECK(tag_share2_client_plan(share_hash, "x", hash, &size) == _tag_share2_full, "a profile not here");
        downloaded = 3;
        {
            byte other[32] = { 8 };
            CHECK(tag_share2_client_plan(other, "x", hash, &size) == _tag_share2_full, "another share's manifest");
        }
        present = 1;
        CHECK(tag_share2_client_plan(share_hash, "x", hash, &size) == _tag_share2_have, "the share here");
        return 0;
    }
    CASE("bad") {
        static char const *const bad[] = {
            "OCEM 2\nid 0123456789abcdef0123456789abcdef\nend\n",
            "OCEM 1\nid 0123456789abcdef0123456789abcdef\n",
            "OCEM 1\nid short\nend\n",
            "OCEM 1\nid 0123456789abcdef0123456789abcdef\ntag\tweap\tonly three fields\nend\n",
            "OCEM 1\nid 0123456789abcdef0123456789abcdef\ntag\twe\tx\t1\tm\tp\nend\n",
        };
        size_t index;

        for (index = 0; index < sizeof(bad) / sizeof(bad[0]); index++)
        {
            manifest_send(bad[index], 4000);
            CHECK(client.complete && !client.parsed, "bad manifest %d taken", (int)index);
            CHECK(tag_share2_client_plan(share_hash, "x", hash, &size) == _tag_share2_full, "bad %d not whole", (int)index);
        }
        /* (a part out of its place: none of it) */
        {
            struct manifest_message message;

            memset(&message, 0, sizeof(message));
            message.header.header = 8;
            message.header.type = _distributed_message_tag_manifest;
            message.header.count = 1;
            memcpy(message.share_hash, share_hash, 32);
            message.total = 100;
            message.offset = 0;
            message.count = 50;
            tag_share2_handle_message(NONE, (word *)&message, (word)(MANIFEST_HEAD_BYTES + 50), TRUE);
            message.offset = 60;
            message.count = 40;
            tag_share2_handle_message(NONE, (word *)&message, (word)(MANIFEST_HEAD_BYTES + 40), TRUE);
            CHECK(!client.complete, "a part out of place taken");
            /* (the gap's part: in its place, but the one after it was not) */
            message.offset = 50;
            message.count = 10;
            tag_share2_handle_message(NONE, (word *)&message, (word)(MANIFEST_HEAD_BYTES + 10), TRUE);
            CHECK(!client.complete, "a manifest of parts out of order taken");
            CHECK(tag_share2_client_plan(share_hash, "x", hash, &size) == _tag_share2_wait, "half a manifest");
            message.offset = 60;
            message.count = 40;
            /* (from a client, or with a count past its size) */
            message.offset = 50;
            message.count = 50;
            tag_share2_handle_message(0, (word *)&message, (word)(MANIFEST_HEAD_BYTES + 50), TRUE);
            CHECK(!client.complete, "a client's part taken");
            tag_share2_handle_message(NONE, (word *)&message, (word)(MANIFEST_HEAD_BYTES + 40), TRUE);
            CHECK(!client.complete, "a short part taken");
        }
        return 0;
    }
    if (!strcmp(case_name, "dedup-dos"))
    {
        struct delta_request_message req;
        word sz;

        connection = _game_connection_network_server;
        tag_share2_reset();
        tag_share2_hosted(1, share_hash);
        mock_hash_ok = 1;
        mock_delta_built = 2;
        delta_calls = packed_delta_calls = 0;
        memset(&req, 0, sizeof(req));
        req.header.header = 8;
        req.header.type = _distributed_message_tag_delta_request;
        req.header.count = 1;
        memcpy(req.share_hash, share_hash, sizeof(share_hash));
        req.pad = DELTA_REQUEST_FLAG_PACKED;
        req.count = 7;
        req.tags[0] = 2;
        req.tags[1] = 2;
        req.tags[2] = 2;
        req.tags[3] = 2;
        req.tags[4] = 1;
        req.tags[5] = 2;
        req.tags[6] = 1;
        sz = (word)(DELTA_REQUEST_HEAD_BYTES + req.count * sizeof(word));
        now = 2000;
        tag_share2_handle_message(0, (word *)&req, sz, TRUE);
        CHECK(delta_calls == 1 && packed_delta_calls == 1, "delta build ran once packed");
        CHECK(last_delta_count == 2 && last_delta_tags[0] == 2 && last_delta_tags[1] == 1,
            "duplicate tags deduplicated before build");
        return 0;
    }
    if (!strcmp(case_name, "rate-limit"))
    {
        struct delta_request_message req;
        word sz;

        connection = _game_connection_network_server;
        tag_share2_reset();
        tag_share2_hosted(1, share_hash);
        mock_hash_ok = 1;
        delta_calls = 0;
        memset(&req, 0, sizeof(req));
        req.header.header = 8;
        req.header.type = _distributed_message_tag_delta_request;
        req.header.count = 1;
        memcpy(req.share_hash, share_hash, sizeof(share_hash));
        req.count = 1;
        req.tags[0] = 0;
        sz = (word)(DELTA_REQUEST_HEAD_BYTES + sizeof(word));
        now = 1000;
        tag_share2_handle_message(0, (word *)&req, sz, TRUE);
        now = 2500;
        tag_share2_handle_message(0, (word *)&req, sz, TRUE);
        CHECK(delta_calls == 1, "cooldown suppressed rapid second request");
        now = 6000;
        tag_share2_handle_message(0, (word *)&req, sz, TRUE);
        CHECK(delta_calls == 2, "request allowed after 5s cooldown");
        return 0;
    }
    if (!strcmp(case_name, "owner-mismatch"))
    {
        char mismatch[2048];

        snprintf(mismatch, sizeof(mismatch),
            "OCEM 1\nid 0123456789abcdef0123456789abcdef\nowner EVIL-COPY\nrevision 99\nunreliable 0\nname Spoof\n"
            "tag\tweap\tcccccccccccccccccccccccccccccccc\t100\tmap one\tweapons\\a\\a\nend\n");
        mock_local_owner = "ABCD-EFGH";
        mock_local_unreliable = 0;
        manifest_send(mismatch, 4000);
        CHECK(tag_share2_client_plan(share_hash, "x", hash, &size) == _tag_share2_full,
            "owner mismatch forces full copy instead of overwriting");
        return 0;
    }
    if (!strcmp(case_name, "unreliable-downgrade"))
    {
        char unrel[2048];

        snprintf(unrel, sizeof(unrel),
            "OCEM 1\nid 0123456789abcdef0123456789abcdef\nowner ABCD-EFGH\nrevision 99\nunreliable 1\nname Downgrade\n"
            "tag\tweap\tcccccccccccccccccccccccccccccccc\t100\tmap one\tweapons\\a\\a\nend\n");
        mock_local_owner = "ABCD-EFGH";
        mock_local_unreliable = 0;
        manifest_send(unrel, 4000);
        CHECK(tag_share2_client_plan(share_hash, "x", hash, &size) == _tag_share2_full,
            "unreliable manifest cannot overwrite reliable local profile");
        return 0;
    }
    if (!strcmp(case_name, "packed-flag"))
    {
        struct delta_request_message req;

        connection = _game_connection_network_client;
        sends = 0;
        manifest_send(good, 4000);
        CHECK(tag_share2_client_plan(share_hash, "x", hash, &size) == _tag_share2_wait, "client asks");
        CHECK(sends == 1, "one request sent");
        memcpy(&req, sent, sent_size);
        CHECK((req.pad & DELTA_REQUEST_FLAG_PACKED) != 0, "client sets packed flag");

        /* Host honors pad == 0 (legacy raw) vs pad == 1 (packed) */
        connection = _game_connection_network_server;
        tag_share2_reset();
        tag_share2_hosted(1, share_hash);
        mock_hash_ok = 1;
        raw_delta_calls = packed_delta_calls = 0;
        req.pad = 0;
        now = 1000;
        tag_share2_handle_message(0, (word *)&req, sent_size, TRUE);
        req.pad = DELTA_REQUEST_FLAG_PACKED;
        now = 7000;
        tag_share2_handle_message(0, (word *)&req, sent_size, TRUE);
        CHECK(raw_delta_calls == 1 && packed_delta_calls == 1, "host routes packed vs legacy requests");
        return 0;
    }
    if (!strcmp(case_name, "delta-too-large-fallback"))
    {
        struct delta_request_message req;
        struct delta_offer_message offer;
        word sz;

        connection = _game_connection_network_server;
        tag_share2_reset();
        tag_share2_hosted(1, share_hash);
        tag_share2_hosted_size(1000);
        mock_hash_ok = 1;
        mock_delta_built = 1;
        archive_removed = 0;
        memset(&req, 0, sizeof(req));
        req.header.header = 8;
        req.header.type = _distributed_message_tag_delta_request;
        req.header.count = 1;
        memcpy(req.share_hash, share_hash, sizeof(share_hash));
        req.pad = DELTA_REQUEST_FLAG_PACKED;
        req.count = 1;
        req.tags[0] = 0;
        sz = (word)(DELTA_REQUEST_HEAD_BYTES + sizeof(word));

        /* 800 >= 80% of 1000 -> fallback */
        mock_delta_hash_size = 800;
        now = 1000;
        tag_share2_handle_message(0, (word *)&req, sz, TRUE);
        CHECK(last_server_sent_size == sizeof(offer), "offer sent");
        memcpy(&offer, last_server_sent, sizeof(offer));
        CHECK(offer.made == 0 && !host.deltas[0].made && archive_removed == 1,
            "oversized delta (>=80%%) rejected and cleaned");

        /* 799 < 80% of 1000 -> accepted */
        mock_delta_hash_size = 799;
        now = 7000;
        tag_share2_handle_message(0, (word *)&req, sz, TRUE);
        memcpy(&offer, last_server_sent, sizeof(offer));
        CHECK(offer.made == 1 && offer.size == 799 && host.deltas[0].made,
            "delta under 80%% threshold accepted");
        return 0;
    }
    CHECK(0, "no case %s", case_name);
    return 1;
}
