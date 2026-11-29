/*
TAG_PUBLISH.H

The Tag Injector's profiles on the community server (tag_publish.c;
api-opence's routes/routes_tag_profiles.js): the instructions to make a
profile again (each tag's map, its version or Workshop item, its
fingerprint, its settings and edits), never its tags.

- A profile of the player's own (made here, or a copy: never a downloaded
  one, nor an OLD FORMAT one's copy) is published PUBLIC (on its owner's
  creator profile), UNLISTED (given by its id) or PRIVATE (its owner's), as
  its PUBLISH row says, and sent again each time its revision changes;
  OFF withdraws it.
- A downloaded profile is boosted (its BOOST row): shown on this player's
  creator profile, its owner named.
- The downloaded profiles' newer revisions are asked for at the main menu
  and every UPDATE_CHECK minutes: one newer is said once, and its row in
  DOWNLOADED PROFILES says UPDATE.
- A player's creator profile lists the profiles they published and boosted
  (tag_publish_player_*), with how many players downloaded each.
- A profile downloaded (a host's share joined, or made again from its maps)
  is told to the server (tag_publish_downloaded), which counts it once per
  account.
*/

#ifndef __TAG_PUBLISH_H
#define __TAG_PUBLISH_H
#pragma once

#include "cseries.h"

/* each tick (tag_injector_tick) */
void tag_publish_tick(void);

/* (the Tag Injector's menus) whether a profile can be published (the
player's own, not unreliable), and its PUBLISH row's state; the next or
last of OFF, PUBLIC, UNLISTED and PRIVATE. Its BOOST row's (a downloaded
one's), and its turning on or off. FALSE when it cannot be */
boolean tag_publish_allowed(long profile);
void tag_publish_state_text(long profile, char *text, short size);
boolean tag_publish_step(long profile, short step);
void tag_publish_boost_text(long profile, char *text, short size);
boolean tag_publish_boost_toggle(long profile);

/* (a player's card's creator profile) their profiles asked for (a code or
public id): published and boosted; how many of each came, and each's name,
owner and revision. FALSE while none came */
void tag_publish_player_want(char const *code);
boolean tag_publish_player_had(char const *code);
short tag_publish_player_count(boolean boosted);
boolean tag_publish_player_entry(boolean boosted, short index, char const **name, char const **owner, long *revision);
/* ... an entry's profile id (""), how many players downloaded it, and the
player's asked for again */
char const *tag_publish_player_entry_id(boolean boosted, short index);
long tag_publish_player_entry_downloads(boolean boosted, short index);
/* ... and its published pictures' hashes (into hashes: PROFILE_PICTURES_CHOSEN
at most), their count */
short tag_publish_player_entry_pictures(boolean boosted, short index, char const **hashes);
void tag_publish_player_refresh(void);

/* another's profile downloaded, told to the server to be counted on it
(once per account; its owner's own never): via "join" (a host's share of
it) or "rebuild" (made again from its maps) */
void tag_publish_downloaded(char const *id, char const *via);

#endif
