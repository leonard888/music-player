"""Playback queue manager supporting playlist shuffle, repeat modes, and Play Next priority queue."""
from __future__ import annotations

import random
from typing import List, Optional, Tuple

from src.models import Track


class PlaybackQueueManager:
    """Manages playlist playback order, shuffle, repeat, and an independent 'Play Next' queue."""

    REPEAT_MODES = ("off", "all", "one")

    def __init__(self) -> None:
        self.original_queue: List[Track] = []
        self.queue: List[Track] = []
        self.current_index: int = -1
        self.up_next: List[Track] = []
        self.current_track: Optional[Track] = None
        self.playing_from_up_next: bool = False
        self.history: List[Tuple[Track, Optional[int]]] = []
        self.shuffle_enabled: bool = False
        self.repeat_mode: str = "off"
        self.is_radio_mode: bool = False
        self.queue_source_label: str = "Playlist"

    # ------------------------------------------------------------------ Playlist & Shuffle
    def set_playlist(
        self,
        tracks: List[Track],
        start_index: int = 0,
        shuffle: Optional[bool] = None,
        is_radio: bool = False,
        source_label: str = "Playlist",
    ) -> Optional[Track]:
        """Load a playlist/track list and select the starting track."""
        if not tracks:
            return None

        if self.current_track is not None:
            self._push_history(
                self.current_track,
                None if self.playing_from_up_next else self.current_index,
            )

        self.original_queue = list(tracks)
        self.is_radio_mode = bool(is_radio)
        self.queue_source_label = source_label or ("Radio Mix" if is_radio else "Playlist")
        if shuffle is not None:
            self.shuffle_enabled = bool(shuffle)

        start_index = max(0, min(start_index, len(self.original_queue) - 1))

        if self.shuffle_enabled:
            chosen = self.original_queue[start_index]
            rest = [t for i, t in enumerate(self.original_queue) if i != start_index]
            random.shuffle(rest)
            self.queue = [chosen] + rest
            self.current_index = 0
        else:
            self.queue = list(self.original_queue)
            self.current_index = start_index

        self.current_track = self.queue[self.current_index]
        self.playing_from_up_next = False
        return self.current_track

    def append_to_playlist_queue(self, tracks: List[Track]) -> int:
        """Append recommended/radio tracks without interrupting current playback.

        Returns the number of new unique tracks added.
        """
        existing_ids = {t.id for t in self.original_queue}
        if self.current_track is not None:
            existing_ids.add(self.current_track.id)

        new_tracks: List[Track] = []
        for t in tracks:
            if t.id not in existing_ids:
                existing_ids.add(t.id)
                new_tracks.append(t)

        if not new_tracks:
            return 0

        self.original_queue.extend(new_tracks)
        if self.shuffle_enabled:
            extra = list(new_tracks)
            random.shuffle(extra)
            self.queue.extend(extra)
        else:
            self.queue.extend(new_tracks)
        return len(new_tracks)

    def shuffle_play(self, tracks: List[Track]) -> Optional[Track]:
        """Enable shuffle and immediately start playing a random track from the list."""
        if not tracks:
            return None
        start_idx = random.randrange(len(tracks))
        return self.set_playlist(tracks, start_index=start_idx, shuffle=True)

    def toggle_shuffle(self) -> bool:
        """Toggle shuffle without interrupting the currently playing track."""
        self.shuffle_enabled = not self.shuffle_enabled
        if not self.original_queue:
            return self.shuffle_enabled

        anchor: Optional[Track] = None
        if 0 <= self.current_index < len(self.queue):
            anchor = self.queue[self.current_index]

        if self.shuffle_enabled:
            if anchor is not None:
                removed = False
                rest: List[Track] = []
                for t in self.original_queue:
                    if not removed and (t is anchor or t.id == anchor.id):
                        removed = True
                        continue
                    rest.append(t)
                random.shuffle(rest)
                self.queue = [anchor] + rest
                self.current_index = 0
            else:
                self.queue = list(self.original_queue)
                random.shuffle(self.queue)
        else:
            self.queue = list(self.original_queue)
            if anchor is not None:
                found_idx = self._find_track_index(self.queue, anchor)
                if found_idx >= 0:
                    self.current_index = found_idx

        return self.shuffle_enabled

    def cycle_repeat(self) -> str:
        """Cycle repeat mode: off -> all -> one -> off."""
        idx = self.REPEAT_MODES.index(self.repeat_mode)
        self.repeat_mode = self.REPEAT_MODES[(idx + 1) % len(self.REPEAT_MODES)]
        return self.repeat_mode

    # ------------------------------------------------------------------ Play Next (Outside Playlist)
    def add_play_next(self, track: Track) -> bool:
        """Insert a track at the front of Up Next (outside the playlist).

        Returns True if nothing was playing and this track should start playing immediately.
        """
        if self.current_track is None:
            self.current_track = track
            self.playing_from_up_next = True
            return True
        self.up_next.insert(0, track)
        return False

    def add_to_up_next(self, track: Track) -> bool:
        """Append a track to the end of Up Next (outside the playlist).

        Returns True if nothing was playing and this track should start playing immediately.
        """
        if self.current_track is None:
            self.current_track = track
            self.playing_from_up_next = True
            return True
        self.up_next.append(track)
        return False

    def remove_up_next(self, index: int) -> None:
        if 0 <= index < len(self.up_next):
            self.up_next.pop(index)

    def clear_up_next(self) -> None:
        self.up_next.clear()

    def play_up_next_at(self, index: int) -> Optional[Track]:
        """Jump directly to a track in the Up Next queue."""
        if not (0 <= index < len(self.up_next)):
            return None
        if self.current_track is not None:
            self._push_history(
                self.current_track,
                None if self.playing_from_up_next else self.current_index,
            )
        nxt = self.up_next.pop(index)
        self.current_track = nxt
        self.playing_from_up_next = True
        return nxt

    def jump_to_playlist_index(self, index: int) -> Optional[Track]:
        """Jump directly to an index in the active playlist queue."""
        if not (0 <= index < len(self.queue)):
            return None
        if self.current_track is not None:
            self._push_history(
                self.current_track,
                None if self.playing_from_up_next else self.current_index,
            )
        self.current_index = index
        self.current_track = self.queue[index]
        self.playing_from_up_next = False
        return self.current_track

    # ------------------------------------------------------------------ Navigation
    def next_track(self, auto: bool = False) -> Optional[Track]:
        """Advance to the next track: Repeat-One (if auto) -> Up Next -> Playlist."""
        if auto and self.repeat_mode == "one" and self.current_track is not None:
            return self.current_track

        if self.current_track is not None:
            self._push_history(
                self.current_track,
                None if self.playing_from_up_next else self.current_index,
            )

        # 1. Priority Up Next queue (added from Search / Play Next, outside playlist)
        if self.up_next:
            nxt = self.up_next.pop(0)
            self.current_track = nxt
            self.playing_from_up_next = True
            return nxt

        # 2. Next track in active playlist queue
        if self.queue and self.current_index + 1 < len(self.queue):
            self.current_index += 1
            self.current_track = self.queue[self.current_index]
            self.playing_from_up_next = False
            return self.current_track

        # 3. Wrap around if Repeat All is active
        if self.queue and self.repeat_mode == "all":
            if self.shuffle_enabled and len(self.queue) > 1:
                last = self.queue[-1]
                reshuffled = list(self.original_queue)
                random.shuffle(reshuffled)
                if reshuffled[0].id == last.id:
                    reshuffled.append(reshuffled.pop(0))
                self.queue = reshuffled
            self.current_index = 0
            self.current_track = self.queue[0]
            self.playing_from_up_next = False
            return self.current_track

        return None

    def previous_track(self) -> Optional[Track]:
        """Go back to the previously played track."""
        if self.history:
            prev_track, prev_idx = self.history.pop()
            self.current_track = prev_track
            if prev_idx is not None and 0 <= prev_idx < len(self.queue):
                self.current_index = prev_idx
                self.playing_from_up_next = False
            else:
                self.playing_from_up_next = True
            return prev_track

        if self.queue and self.current_index > 0:
            self.current_index -= 1
            self.current_track = self.queue[self.current_index]
            self.playing_from_up_next = False
            return self.current_track

        return None

    # ------------------------------------------------------------------ Views / Helpers
    def upcoming_playlist_tracks(self) -> List[Track]:
        if not self.queue:
            return []
        if 0 <= self.current_index < len(self.queue):
            return self.queue[self.current_index + 1 :]
        return list(self.queue)

    def all_known_tracks(self) -> List[Track]:
        tracks: List[Track] = []
        if self.current_track is not None:
            tracks.append(self.current_track)
        tracks.extend(self.up_next)
        tracks.extend(self.queue)
        return tracks

    def snapshot_queue(self) -> Tuple[List[Track], int]:
        """Build a combined queue view and current index for the Web Companion."""
        if self.current_track is None:
            return list(self.up_next) + list(self.queue), -1
        combined = [self.current_track] + list(self.up_next) + self.upcoming_playlist_tracks()
        return combined, 0

    def _push_history(self, track: Track, playlist_idx: Optional[int]) -> None:
        self.history.append((track, playlist_idx))
        if len(self.history) > 100:
            self.history.pop(0)

    @staticmethod
    def _find_track_index(tracks: List[Track], target: Track) -> int:
        for i, t in enumerate(tracks):
            if t is target:
                return i
        for i, t in enumerate(tracks):
            if t.id == target.id:
                return i
        return -1
