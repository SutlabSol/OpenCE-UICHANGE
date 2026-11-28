/*
TAG_REBUILD.H

A Tag Injector profile made again from its maps (tag_rebuild.c), by the
instructions its owner published (tag_publish.h; api-opence's GET
/tag-profiles/:id): each tag taken out of its map as the owner took it, its
fingerprint checked against the owner's, and its settings and edits theirs.

- The instructions read, the plan: each map the tags come from, and whether
  it is here (that version, in custom_maps or mcc_maps), can be downloaded
  from FractumSeraph's map archive (its size), or is not to be had (an MCC
  map's Workshop item not downloaded, a map of no version known, or none
  the archive has).
- Confirmed (tag_rebuild_confirm), the maps not here downloaded one at a
  time, then each map's tags taken out, its stock tags named, and their
  settings and edits set. Each map downloaded for it is kept, or deleted
  once its tags are out (tag_rebuild_keep_maps_toggle).
- Made into: a downloaded profile of the id (in place: an update), or a new
  one: the player's own (made again on another install: its id back, as
  published) or a downloaded profile of its owner's.
*/

#ifndef __TAG_REBUILD_H
#define __TAG_REBUILD_H
#pragma once

#include "cseries.h"

enum
{
	_tag_rebuild_idle,
	/* the instructions asked for */
	_tag_rebuild_fetching,
	/* its maps looked for (the archive's list read) */
	_tag_rebuild_planning,
	/* the plan, waiting for the player */
	_tag_rebuild_planned,
	_tag_rebuild_downloading,
	_tag_rebuild_extracting,
	_tag_rebuild_done,
	_tag_rebuild_failed
};

/* each tick (tag_injector_tick) */
void tag_rebuild_tick(void);

/* the profile of that id made again, into the profile given (a downloaded
one of the id), or a new one (NONE): FALSE when one is being made already */
boolean tag_rebuild_start(char const *id, long into);
void tag_rebuild_cancel(void);
boolean tag_rebuild_confirm(void);
short tag_rebuild_state(void);
/* what it is doing, one line; and the plan or what came of it, lines */
void tag_rebuild_status(char *text, short size);
void tag_rebuild_details(char *text, short size);
boolean tag_rebuild_keep_maps(void);
void tag_rebuild_keep_maps_toggle(void);
/* the profile it made (NONE until done) */
long tag_rebuild_made(void);

#endif
