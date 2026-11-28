/* A Tag Injector profile made again from its maps (tag_rebuild.h). */

#include "cseries.h"
#include "cseries/errors.h"

#include "custom_edition_cache.h"
#include "custom_edition_maps.h"
#include "map_share.h"
#include "mcc_maps.h"
#include "tag_injector.h"
#include "tag_rebuild.h"
#include "../src/community_net.h"
#include "../src/map_archive.h"
#include "../src/server_json.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <xtl.h>

/* port/linux/src/port_tag_profiles.c's (port_tag_profiles.h) */
long port_tag_profiles_scan(void);
long port_tag_profiles_find(char const *folder);
char const *port_tag_profiles_folder(long profile);
long port_tag_profiles_create(char const *name);
long port_tag_profiles_tag_count(long profile);
unsigned long port_tag_profiles_tag_group(long profile, long tag);
char const *port_tag_profiles_tag_name(long profile, long tag);
char const *port_tag_profiles_tag_map(long profile, long tag);
long port_tag_profiles_tag_find_from(long profile, unsigned long group, char const *name, char const *map);
int port_tag_profiles_tag_remove(long profile, long tag);
long port_tag_profiles_tag_add_stock(long profile, unsigned long group, char const *name);
int port_tag_profiles_tag_set_enabled(long profile, long tag, int enabled);
int port_tag_profiles_tag_set_option(long profile, long tag, char const *key, char const *value);
int port_tag_profiles_tag_set_edit(long profile, long tag, char const *key, double value);
int port_tag_profiles_tag_clear_edits(long profile, long tag, char const *prefix);
int port_tag_profiles_tag_fingerprint(long profile, long tag, char *digits, unsigned long size);
int port_tag_profiles_tag_is_stock(long profile, long tag);
char const *port_tag_profiles_owner_id(void);
int port_tag_profiles_identity_adopt(long profile, char const *id, long revision);
int port_tag_profiles_downloaded_identity(long profile, char const *id, char const *owner, char const *const *authors,
	int author_count, long revision, int unreliable, char const *share);
void port_tag_profiles_downloaded_writes(int allowed);
unsigned long system_milliseconds(void);

/* ---------- constants */

enum
{
	REBUILD_ANSWER_BYTES = 512 * 1024,
	REBUILD_TAGS = 256,
	REBUILD_MAPS = 64,
	REBUILD_EDITS = 4096,
	REBUILD_AUTHORS = 16,
	REBUILD_SETTINGS = 9,
	/* the archive's list waited for this long before its maps are taken as none */
	REBUILD_ARCHIVE_WAIT_MILLISECONDS = 20000,
};

/* where a map is to come from */
enum
{
	_map_source_custom,
	_map_source_mcc,
	_map_source_none,
};

/* where a map is */
enum
{
	_map_looking,
	_map_here,
	_map_archive,
	_map_unavailable,
	_map_workshop_missing,
	_map_done,
};

static char const *const setting_keys[REBUILD_SETTINGS] = { "faction", "type", "class", "custom_type", "hud", "name",
	"pickup", "pickup_text", "third_person" };

/* ---------- structures */

struct rebuild_tag
{
	unsigned long group;
	char path[256];
	char map[64];
	char fingerprint[40];
	short map_index;
	boolean stock;
	boolean enabled;
	char settings[REBUILD_SETTINGS][32];
	boolean made;
	boolean checked;
	boolean differs;
};

struct rebuild_map
{
	short source;
	short state;
	char name[64];
	char file[128];
	char version[12];
	char workshop[24];
	unsigned long long size;
	char path[256];
	boolean downloaded;
};

struct rebuild_edit
{
	short tag;
	char key[48];
	double value;
};

struct rebuild_job
{
	char id[40];
	char name[64];
	char owner[24];
	long revision;
	char authors[REBUILD_AUTHORS][24];
	int author_count;
	struct rebuild_tag tags[REBUILD_TAGS];
	short tag_count;
	struct rebuild_map maps[REBUILD_MAPS];
	short map_count;
	struct rebuild_edit edits[REBUILD_EDITS];
	short edit_count;
	char answer[REBUILD_ANSWER_BYTES];
};

/* ---------- globals */

static struct
{
	short state;
	struct rebuild_job *job;
	int ticket;
	/* the profile made into (its folder: indices change as profiles are made) */
	char folder[64];
	boolean into_downloaded;
	boolean keep;
	short cursor;
	unsigned long planning_since;
	char message[200];
	long made;
} rebuild = { _tag_rebuild_idle, NULL, 0, "", FALSE, TRUE, 0, 0, "", NONE };

/* ---------- private code */

static void rebuild_release(
	void)
{
	if (rebuild.ticket)
		community_net_forget(rebuild.ticket);
	rebuild.ticket = 0;
	/* (the game's free refuses NULL: cseries.h's match_free) */
	if (rebuild.job)
		free(rebuild.job);
	rebuild.job = NULL;
}

static void rebuild_fail(
	char const *why)
{
	snprintf(rebuild.message, sizeof(rebuild.message), "%s", why);
	error(_error_silent, "tag rebuild: %s", why);
	port_tag_profiles_downloaded_writes(0);
	tag_injector_extract_end();
	rebuild_release();
	rebuild.state = _tag_rebuild_failed;
}

static long rebuild_target(
	void)
{
	return rebuild.folder[0] ? port_tag_profiles_find(rebuild.folder) : NONE;
}

static void text_of(
	struct server_json_document const *document,
	int token,
	char const *key,
	char *text,
	int size)
{
	server_json_get_string(document, server_json_member(document, token, key), text, size);
}

/* a tag's map in the plan, made the first time */
static short plan_map(
	struct rebuild_job *job,
	short source,
	char const *name,
	char const *file,
	char const *version,
	char const *workshop)
{
	short index;

	for (index = 0; index < job->map_count; index++)
	{
		struct rebuild_map const *map = &job->maps[index];

		if (map->source == source && !_stricmp(map->name, name) && !strcmp(map->version, version) &&
			!strcmp(map->workshop, workshop))
			return index;
	}
	if (job->map_count == REBUILD_MAPS)
		return NONE;
	index = job->map_count++;
	csmemset(&job->maps[index], 0, sizeof(job->maps[index]));
	job->maps[index].source = source;
	job->maps[index].state = source == _map_source_none ? _map_unavailable : _map_looking;
	snprintf(job->maps[index].name, sizeof(job->maps[index].name), "%s", name);
	snprintf(job->maps[index].file, sizeof(job->maps[index].file), "%s", file);
	snprintf(job->maps[index].version, sizeof(job->maps[index].version), "%s", version);
	snprintf(job->maps[index].workshop, sizeof(job->maps[index].workshop), "%s", workshop);
	return index;
}

/* the instructions read into the job: FALSE when they are not */
static boolean instructions_read(
	struct rebuild_job *job)
{
	struct server_json_document document;
	int data, profile, list, authors;
	short index;
	double revision = 0;
	boolean read;

	if (!server_json_parse_tokens(&document, job->answer, (int)strlen(job->answer), 12, 65536))
		return FALSE;
	data = server_json_member(&document, 0, "data");
	profile = data >= 0 ? server_json_member(&document, data, "profile") : -1;
	list = profile >= 0 ? server_json_member(&document, profile, "tags") : -1;
	read = list >= 0;
	if (read)
	{
		text_of(&document, profile, "name", job->name, sizeof(job->name));
		text_of(&document, profile, "owner", job->owner, sizeof(job->owner));
		server_json_get_number(&document, server_json_member(&document, profile, "revision"), &revision);
		job->revision = (long)revision;
		authors = server_json_member(&document, profile, "authors");
		for (index = 0; authors >= 0 && index < REBUILD_AUTHORS; index++)
		{
			int author = server_json_element(&document, authors, index);

			if (author < 0)
				break;
			server_json_get_string(&document, author, job->authors[job->author_count], sizeof(job->authors[0]));
			job->author_count++;
		}
	}
	for (index = 0; read && index < REBUILD_TAGS; index++)
	{
		int entry = server_json_element(&document, list, index);
		struct rebuild_tag *tag = &job->tags[job->tag_count];
		char group[8] = "";
		char source[16] = "";
		char file[128] = "";
		char version[12] = "";
		char workshop[24] = "";
		int settings, edits, enabled;
		short key;

		if (entry < 0)
			break;
		csmemset(tag, 0, sizeof(*tag));
		text_of(&document, entry, "group", group, sizeof(group));
		text_of(&document, entry, "path", tag->path, sizeof(tag->path));
		text_of(&document, entry, "map", tag->map, sizeof(tag->map));
		text_of(&document, entry, "source", source, sizeof(source));
		text_of(&document, entry, "mapFile", file, sizeof(file));
		text_of(&document, entry, "mapVersion", version, sizeof(version));
		text_of(&document, entry, "workshop", workshop, sizeof(workshop));
		text_of(&document, entry, "fingerprint", tag->fingerprint, sizeof(tag->fingerprint));
		if (!group[0] || !tag->path[0])
			continue;
		for (key = 0; key < 4; key++)
			tag->group = tag->group << 8 | (unsigned char)(group[key] ? group[key] : ' ');
		tag->enabled = !server_json_get_boolean(&document, server_json_member(&document, entry, "enabled"), &enabled) ||
			enabled;
		settings = server_json_member(&document, entry, "settings");
		for (key = 0; settings >= 0 && key < REBUILD_SETTINGS; key++)
			text_of(&document, settings, setting_keys[key], tag->settings[key], sizeof(tag->settings[0]));
		/* (its edits: a table of numbers, each key then its value) */
		edits = server_json_member(&document, entry, "edits");
		if (edits >= 0 && document.tokens[edits].type == _server_json_object)
		{
			int token = edits + 1;
			int member;

			for (member = 0; member < document.tokens[edits].size && job->edit_count < REBUILD_EDITS; member++)
			{
				struct rebuild_edit *edit = &job->edits[job->edit_count];

				if (token < 0 || token + 1 >= document.count)
					break;
				server_json_get_string(&document, token, edit->key, sizeof(edit->key));
				if (edit->key[0] && server_json_get_number(&document, token + 1, &edit->value))
				{
					edit->tag = job->tag_count;
					job->edit_count++;
				}
				token = server_json_skip(&document, token + 1);
			}
		}
		tag->stock = !strcmp(source, "stock");
		tag->map_index = tag->stock ? NONE :
			!strcmp(source, "custom") ? plan_map(job, _map_source_custom, tag->map, file, version, "") :
			!strcmp(source, "mcc") ? plan_map(job, _map_source_mcc, tag->map, file, "", workshop) :
			plan_map(job, _map_source_none, tag->map, file, version, workshop);
		job->tag_count++;
	}
	server_json_document_free(&document);
	return read && strlen(job->id) == 32;
}

/* the maps looked for: here, in the archive, or none. FALSE while the
archive's list is not read */
static boolean plan_maps(
	struct rebuild_job *job,
	unsigned long now)
{
	boolean settled = TRUE;
	short index;

	for (index = 0; index < job->map_count; index++)
	{
		struct rebuild_map *map = &job->maps[index];
		unsigned long version = strtoul(map->version, NULL, 16);

		if (map->state != _map_looking)
			continue;
		if (map->source == _map_source_mcc)
		{
			short count = mcc_maps_count(FALSE);
			short mcc;

			map->state = _map_workshop_missing;
			for (mcc = 0; mcc < count; mcc++)
			{
				char const *level_name = mcc_maps_level_name(mcc);

				if (level_name && !_stricmp(tag_name_strip_path(level_name), map->name) &&
					(!map->workshop[0] || !strcmp(mcc_maps_item_id(mcc), map->workshop)))
				{
					snprintf(map->path, sizeof(map->path), "%s", level_name);
					map->state = _map_here;
					break;
				}
			}
			continue;
		}
		/* (a Custom Edition map: that version here, else the archive's) */
		if (map->version[0] ? custom_edition_map_find_version(map->name, version, map->path) :
			custom_edition_map_file_path(map->name, map->path))
		{
			map->state = _map_here;
			continue;
		}
		if (!map->version[0])
		{
			map->state = _map_unavailable;
			continue;
		}
		map_archive_start();
		switch (map_archive_lookup(map->name, version, &map->size))
		{
		case MAP_ARCHIVE_LOOKUP_FOUND:
			map->state = _map_archive;
			break;
		case MAP_ARCHIVE_LOOKUP_MISSING:
			map->state = _map_unavailable;
			break;
		default:
			if (now - rebuild.planning_since < REBUILD_ARCHIVE_WAIT_MILLISECONDS)
				settled = FALSE;
			else
				map->state = _map_unavailable;
			break;
		}
	}
	return settled;
}

/* the profile made into: the downloaded one given, else a new one */
static boolean target_make(
	struct rebuild_job *job)
{
	long target;
	long tag;
	short index;

	if (rebuild.into_downloaded)
	{
		target = rebuild_target();
		if (target == NONE)
			return FALSE;
		/* (its tags the owner's has not, taken out) */
		port_tag_profiles_downloaded_writes(1);
		for (tag = port_tag_profiles_tag_count(target) - 1; tag >= 0; tag--)
		{
			boolean kept = FALSE;

			for (index = 0; index < job->tag_count && !kept; index++)
			{
				kept = job->tags[index].group == port_tag_profiles_tag_group(target, tag) &&
					!_stricmp(job->tags[index].path, port_tag_profiles_tag_name(target, tag)) &&
					!strcmp(job->tags[index].map, port_tag_profiles_tag_map(target, tag));
			}
			if (!kept)
				port_tag_profiles_tag_remove(target, tag);
		}
		return TRUE;
	}
	target = port_tag_profiles_create(job->name[0] ? job->name : "Rebuilt profile");
	if (target == NONE)
		return FALSE;
	snprintf(rebuild.folder, sizeof(rebuild.folder), "%s", port_tag_profiles_folder(target));
	return TRUE;
}

/* a map's tags taken out of it */
static void extract_map(
	struct rebuild_job *job,
	short map_index)
{
	struct rebuild_map *map = &job->maps[map_index];
	short index;

	if (!tag_injector_extract_begin(map->path, map->source == _map_source_mcc, map->name))
	{
		error(_error_silent, "tag rebuild: %s cannot be opened", map->path);
		map->state = _map_unavailable;
		return;
	}
	for (index = 0; index < job->tag_count; index++)
	{
		struct rebuild_tag *tag = &job->tags[index];
		char reason[160];
		long target = rebuild_target();
		long made;
		char digits[40];

		if (tag->map_index != map_index || target == NONE)
			continue;
		if (!tag_injector_extract_tag(target, tag->group, tag->path, reason, sizeof(reason)))
		{
			error(_error_silent, "tag rebuild: %s of %s: %s", tag->path, map->name, reason);
			continue;
		}
		tag->made = TRUE;
		/* (the bundle the owner's was, by its fingerprint) */
		made = port_tag_profiles_tag_find_from(target, tag->group, tag->path, tag->map);
		if (tag->fingerprint[0] && made != NONE && port_tag_profiles_tag_fingerprint(target, made, digits, sizeof(digits)))
		{
			tag->checked = TRUE;
			tag->differs = strcmp(digits, tag->fingerprint) != 0;
			if (tag->differs)
				error(_error_silent, "tag rebuild: %s of %s is not the owner's (another bundle): kept", tag->path,
					map->name);
		}
	}
	tag_injector_extract_end();
	map->state = _map_done;
	/* (a map downloaded for this alone, let go once its tags are out) */
	if (map->downloaded && !rebuild.keep)
	{
		if (DeleteFileA(map->path))
			error(_error_silent, "tag rebuild: %s deleted, its tags taken out", map->path);
		custom_edition_maps_look_again();
	}
}

/* the settings and edits the owner's, the stock tags named, and the
profile's identity: the end */
static void finish(
	struct rebuild_job *job)
{
	long target = rebuild_target();
	char const *authors[REBUILD_AUTHORS];
	short index;
	short made = 0;
	short checked = 0;
	short differ = 0;
	int author;

	for (index = 0; target != NONE && index < job->tag_count; index++)
	{
		struct rebuild_tag *tag = &job->tags[index];
		long kept;
		short key;
		short edit;

		if (tag->stock && port_tag_profiles_tag_find_from(target, tag->group, tag->path, tag->map) == NONE)
			tag->made = port_tag_profiles_tag_add_stock(target, tag->group, tag->path) != NONE;
		else if (tag->stock)
			tag->made = TRUE;
		kept = tag->made ? port_tag_profiles_tag_find_from(target, tag->group, tag->path, tag->map) : NONE;
		/* (a stock tag of another number: by its path) */
		if (kept == NONE && tag->stock)
		{
			long count = port_tag_profiles_tag_count(target);

			for (kept = count - 1; kept >= 0; kept--)
			{
				if (port_tag_profiles_tag_is_stock(target, kept) && port_tag_profiles_tag_group(target, kept) == tag->group &&
					!_stricmp(port_tag_profiles_tag_name(target, kept), tag->path))
					break;
			}
		}
		if (kept == NONE || kept < 0)
			continue;
		made++;
		checked += tag->checked;
		differ += tag->differs;
		port_tag_profiles_tag_set_enabled(target, kept, tag->enabled);
		for (key = 0; key < REBUILD_SETTINGS; key++)
			port_tag_profiles_tag_set_option(target, kept, setting_keys[key], tag->settings[key]);
		port_tag_profiles_tag_clear_edits(target, kept, "");
		for (edit = 0; edit < job->edit_count; edit++)
		{
			if (job->edits[edit].tag == index)
				port_tag_profiles_tag_set_edit(target, kept, job->edits[edit].key, job->edits[edit].value);
		}
	}
	port_tag_profiles_downloaded_writes(0);
	if (target != NONE)
	{
		for (author = 0; author < job->author_count; author++)
			authors[author] = job->authors[author];
		if (port_tag_profiles_owner_id()[0] && !strcmp(job->owner, port_tag_profiles_owner_id()))
			port_tag_profiles_identity_adopt(target, job->id, job->revision);
		else
			port_tag_profiles_downloaded_identity(target, job->id, job->owner, authors, job->author_count, job->revision, 0,
				"");
	}
	port_tag_profiles_scan();
	rebuild.made = rebuild_target();
	snprintf(rebuild.message, sizeof(rebuild.message), "Made %s: %d of its %d tags%s%s.", job->name, made,
		job->tag_count, checked ? (differ ? ", some not the owner's bundles (another build of the map)" :
		", each its owner's") : "", made < job->tag_count ? "; the rest's maps are not to be had" : "");
	error(_error_silent, "tag rebuild: %s", rebuild.message);
	rebuild_release();
	rebuild.state = _tag_rebuild_done;
}

/* ---------- public code */

boolean tag_rebuild_start(
	char const *id,
	long into)
{
	char server[256];
	char url[384];

	if (rebuild.state != _tag_rebuild_idle && rebuild.state != _tag_rebuild_done && rebuild.state != _tag_rebuild_failed)
		return FALSE;
	rebuild_release();
	if (!id || strlen(id) != 32 || !community_net_address(server, sizeof(server)))
		return FALSE;
	rebuild.job = malloc(sizeof(*rebuild.job));
	if (!rebuild.job)
		return FALSE;
	csmemset(rebuild.job, 0, sizeof(*rebuild.job));
	snprintf(rebuild.job->id, sizeof(rebuild.job->id), "%s", id);
	snprintf(url, sizeof(url), "%s/tag-profiles/%s", server, id);
	rebuild.ticket = community_net_get(url, NULL, REBUILD_ANSWER_BYTES);
	if (!rebuild.ticket)
	{
		rebuild_release();
		return FALSE;
	}
	rebuild.into_downloaded = into != NONE;
	snprintf(rebuild.folder, sizeof(rebuild.folder), "%s", into != NONE ? port_tag_profiles_folder(into) : "");
	rebuild.cursor = 0;
	rebuild.made = NONE;
	snprintf(rebuild.message, sizeof(rebuild.message), "Reading its instructions...");
	rebuild.state = _tag_rebuild_fetching;
	return TRUE;
}

void tag_rebuild_cancel(
	void)
{
	/* (once its tags are being made, it goes on to its end) */
	if (rebuild.state == _tag_rebuild_extracting)
		return;
	if (rebuild.state == _tag_rebuild_downloading)
		map_archive_fetch_end();
	rebuild_release();
	rebuild.state = _tag_rebuild_idle;
}

boolean tag_rebuild_confirm(
	void)
{
	if (rebuild.state != _tag_rebuild_planned || !rebuild.job)
		return FALSE;
	rebuild.cursor = 0;
	rebuild.state = _tag_rebuild_downloading;
	return TRUE;
}

short tag_rebuild_state(
	void)
{
	return rebuild.state;
}

boolean tag_rebuild_keep_maps(
	void)
{
	return rebuild.keep;
}

void tag_rebuild_keep_maps_toggle(
	void)
{
	rebuild.keep = !rebuild.keep;
}

long tag_rebuild_made(
	void)
{
	return rebuild.made;
}

void tag_rebuild_status(
	char *text,
	short size)
{
	snprintf(text, size, "%s", rebuild.message);
}

void tag_rebuild_details(
	char *text,
	short size)
{
	struct rebuild_job const *job = rebuild.job;
	size_t length = 0;
	short index;

	text[0] = 0;
	if (!job || rebuild.state < _tag_rebuild_planned)
	{
		snprintf(text, size, "%s", rebuild.message);
		return;
	}
	length += (size_t)snprintf(text + length, size - length, "%s by %s, revision %ld: %d tags from %d maps.\n \n",
		job->name, job->owner, job->revision, job->tag_count, job->map_count);
	for (index = 0; index < job->map_count && length < (size_t)size; index++)
	{
		struct rebuild_map const *map = &job->maps[index];
		char const *state = map->state == _map_here ? "here" : map->state == _map_archive ? "from the map archive" :
			map->state == _map_workshop_missing ? "its Workshop item is not downloaded" :
			map->state == _map_done ? "done" : map->state == _map_looking ? "..." : "not to be had";

		if (map->state == _map_archive)
			length += (size_t)snprintf(text + length, size - length, "%s: %s (%.1f MB)\n", map->name, state,
				(double)map->size / (1024.0 * 1024.0));
		else
			length += (size_t)snprintf(text + length, size - length, "%s: %s\n", map->name, state);
	}
}

void tag_rebuild_tick(
	void)
{
	struct rebuild_job *job = rebuild.job;
	unsigned long now = system_milliseconds();

	switch (rebuild.state)
	{
	case _tag_rebuild_fetching:
	{
		int status = 0;
		int result = community_net_poll(rebuild.ticket, &status, job->answer, REBUILD_ANSWER_BYTES);

		if (result == _community_net_waiting)
			return;
		rebuild.ticket = 0;
		if (result != _community_net_answered || status != 200)
		{
			rebuild_fail(status == 404 ? "No such profile is published (or it is its owner's alone)." :
				"The community server did not answer.");
			return;
		}
		if (!instructions_read(job))
		{
			rebuild_fail("The profile's instructions could not be read.");
			return;
		}
		rebuild.planning_since = now;
		snprintf(rebuild.message, sizeof(rebuild.message), "Looking for its maps...");
		rebuild.state = _tag_rebuild_planning;
		return;
	}
	case _tag_rebuild_planning:
		if (!plan_maps(job, now))
			return;
		{
			short missing = 0;
			short index;

			for (index = 0; index < job->map_count; index++)
				missing += job->maps[index].state == _map_unavailable || job->maps[index].state == _map_workshop_missing;
			snprintf(rebuild.message, sizeof(rebuild.message), "%d maps: %d not to be had. START makes it.",
				job->map_count, missing);
		}
		rebuild.state = _tag_rebuild_planned;
		return;
	case _tag_rebuild_downloading:
	{
		struct rebuild_map *map;

		while (rebuild.cursor < job->map_count && job->maps[rebuild.cursor].state != _map_archive)
			rebuild.cursor++;
		if (rebuild.cursor == job->map_count)
		{
			if (!target_make(job))
			{
				rebuild_fail("The profile cannot be made (the log says why).");
				return;
			}
			rebuild.cursor = 0;
			rebuild.state = _tag_rebuild_extracting;
			return;
		}
		map = &job->maps[rebuild.cursor];
		if (!map->downloaded && !map->path[0])
		{
			char file[128];
			char other[256];
			char digits[12];
			short digit;

			/* (another version of the name here: this one beside it, named
			for its version's digits, lowercase, as map sharing names one) */
			snprintf(digits, sizeof(digits), "%s", map->version);
			for (digit = 0; digits[digit]; digit++)
			{
				if (digits[digit] >= 'A' && digits[digit] <= 'F')
					digits[digit] = (char)(digits[digit] - 'A' + 'a');
			}
			if (custom_edition_map_file_path(map->name, other))
				snprintf(file, sizeof(file), "%s_%s.map", map->name, digits);
			else
				snprintf(file, sizeof(file), "%s.map", map->name);
			if (!map_archive_fetch(map->name, strtoul(map->version, NULL, 16), file))
			{
				map->state = _map_unavailable;
				return;
			}
			snprintf(map->path, sizeof(map->path), "...");
			snprintf(rebuild.message, sizeof(rebuild.message), "Downloading %s...", map->name);
			return;
		}
		{
			unsigned long long done = 0;
			unsigned long long total = 0;
			unsigned long rate = 0;
			char why[128] = "";

			switch (map_archive_fetch_status(&done, &total, &rate, NULL, why, sizeof(why)))
			{
			case MAP_ARCHIVE_FETCH_RUNNING:
				snprintf(rebuild.message, sizeof(rebuild.message), "Downloading %s: %llu of %llu MB...", map->name,
					done / (1024 * 1024), total / (1024 * 1024));
				return;
			case MAP_ARCHIVE_FETCH_DONE:
				map_archive_fetch_end();
				custom_edition_maps_look_again();
				map->downloaded = TRUE;
				if (custom_edition_map_find_version(map->name, strtoul(map->version, NULL, 16), map->path))
					map->state = _map_here;
				else
					map->state = _map_unavailable;
				return;
			default:
				map_archive_fetch_end();
				error(_error_silent, "tag rebuild: %s was not downloaded: %s", map->name, why);
				map->path[0] = 0;
				map->state = _map_unavailable;
				return;
			}
		}
	}
	case _tag_rebuild_extracting:
		/* (a map a tick: its tags taken out) */
		while (rebuild.cursor < job->map_count && job->maps[rebuild.cursor].state != _map_here)
			rebuild.cursor++;
		if (rebuild.cursor == job->map_count)
		{
			finish(job);
			return;
		}
		snprintf(rebuild.message, sizeof(rebuild.message), "Taking its tags out of %s...", job->maps[rebuild.cursor].name);
		extract_map(job, rebuild.cursor);
		return;
	default:
		return;
	}
}
